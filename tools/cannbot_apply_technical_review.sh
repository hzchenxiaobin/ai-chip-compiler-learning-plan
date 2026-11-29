#!/usr/bin/env bash
# 使用 cannbot 串行应用每日教程的 technical-review.md，修正教程及其关联产物。
# 默认处理第 001～168 天，也可只处理某一天：
#   ./cannbot_apply_technical_review.sh
#   ./cannbot_apply_technical_review.sh 45
# 在可信环境中需要自动批准 cannbot 工具权限时：
#   CANNBOT_AUTO_APPROVE=1 ./cannbot_apply_technical_review.sh 45
# 可通过 MAX_ATTEMPTS 调整重试次数；报告仍存在时可用 FORCE=1 忽略完成标记重新处理。
# 每篇修订并通过全部校验后删除对应 technical-review.md，失败时保留报告。
# 日志默认保存在 build/cannbot_apply_technical_review/。
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SKILL="$ROOT_DIR/skills/ai-compiler-daily-tutorial/SKILL.md"
TUTORIAL_TOOL="$ROOT_DIR/skills/ai-compiler-daily-tutorial/scripts/tutorial_tools.py"
BUILD_TOOL="$ROOT_DIR/tools/build.py"
TUTORIAL_ROOT="$ROOT_DIR/tutorials"
MAX_DAY=168
MAX_ATTEMPTS="${MAX_ATTEMPTS:-3}"
CANNBOT_AUTO_APPROVE="${CANNBOT_AUTO_APPROVE:-0}"
FORCE="${FORCE:-0}"
LOG_BASE="${LOG_BASE:-$ROOT_DIR/build/cannbot_apply_technical_review}"
APPLY_MARKER='<!-- technical-review-applied: v1 -->'

cd "$ROOT_DIR" || exit 1

for required_command in cannbot python3 tee; do
    if ! command -v "$required_command" > /dev/null 2>&1; then
        echo "错误：找不到 $required_command 命令" >&2
        exit 1
    fi
done

for required_file in "$SKILL" "$TUTORIAL_TOOL" "$BUILD_TOOL"; do
    if [ ! -f "$required_file" ]; then
        echo "错误：找不到必需文件：$required_file" >&2
        exit 1
    fi
done

if [[ ! "$MAX_ATTEMPTS" =~ ^[1-9][0-9]*$ ]]; then
    echo "错误：MAX_ATTEMPTS 必须是正整数" >&2
    exit 2
fi
for boolean_name in CANNBOT_AUTO_APPROVE FORCE; do
    boolean_value="${!boolean_name}"
    if [ "$boolean_value" != "0" ] && [ "$boolean_value" != "1" ]; then
        echo "错误：$boolean_name 只能设为 0 或 1" >&2
        exit 2
    fi
done

if [ "$#" -gt 1 ]; then
    echo "用法：$0 [天数]" >&2
    exit 2
fi

if [ "$#" -eq 1 ]; then
    if [[ ! "$1" =~ ^[0-9]+$ ]]; then
        echo "错误：天数必须是数字" >&2
        exit 2
    fi
    DAY_NUMBER=$((10#$1))
    if [ "$DAY_NUMBER" -lt 1 ] || [ "$DAY_NUMBER" -gt "$MAX_DAY" ]; then
        echo "错误：天数必须在 1～$MAX_DAY 之间" >&2
        exit 2
    fi
    DAYS=("$DAY_NUMBER")
else
    mapfile -t DAYS < <(seq 1 "$MAX_DAY")
fi

RUN_ID="$(date +%Y%m%d-%H%M%S)-$$"
LOG_DIR="$LOG_BASE/$RUN_ID"
if ! mkdir -p "$LOG_DIR"; then
    echo "错误：无法创建日志目录：$LOG_DIR" >&2
    exit 1
fi

CANNBOT_OPTIONS=(--print-logs --log-level WARN)
if [ "$CANNBOT_AUTO_APPROVE" -eq 1 ]; then
    CANNBOT_OPTIONS+=(--dangerously-skip-permissions)
    echo ">>> 警告：已启用 cannbot 工具权限自动批准"
fi
if [ "$FORCE" -eq 1 ]; then
    echo ">>> 已启用 FORCE，将重新处理带有完成标记的教程"
fi
echo ">>> 本次运行日志：$LOG_DIR"

FAILED_DAYS=()
APPLIED_COUNT=0
SKIPPED_COUNT=0

remove_review_report() {
    local report="$1"
    if [ ! -f "$report" ]; then
        return 0
    fi
    if rm -- "$report"; then
        printf '已删除技术校对报告：%s\n' "$report"
    else
        printf '错误：无法删除技术校对报告：%s\n' "$report" >&2
        return 1
    fi
}

for day in "${DAYS[@]}"; do
    DAY_ID="$(printf "%03d" "$day")"
    WEEK_ID="$(printf "%03d" $(( (day - 1) / 7 + 1 )))"
    DAY_DIR="$TUTORIAL_ROOT/week-$WEEK_ID/day-$DAY_ID"
    TUTORIAL="$DAY_DIR/README.md"
    REVIEW_REPORT="$DAY_DIR/technical-review.md"

    echo
    echo "======== 第 $DAY_ID 天 ========"

    if [ ! -f "$TUTORIAL" ]; then
        echo ">>> 教程不存在，记录失败并继续：$TUTORIAL" >&2
        FAILED_DAYS+=("$DAY_ID")
        continue
    fi
    CHECK_OUTPUT=""
    BUILD_OUTPUT=""
    if [ "$FORCE" -eq 0 ] && grep -Fq "$APPLY_MARKER" "$TUTORIAL"; then
        if CHECK_OUTPUT="$(python3 "$TUTORIAL_TOOL" check "$TUTORIAL" 2>&1)" \
            && BUILD_OUTPUT="$(python3 "$BUILD_TOOL" 2>&1)"; then
            if ! REMOVE_OUTPUT="$(remove_review_report "$REVIEW_REPORT" 2>&1)"; then
                printf '>>> 第 %s 天报告删除失败：\n%s\n' "$DAY_ID" "$REMOVE_OUTPUT" >&2
                FAILED_DAYS+=("$DAY_ID")
                continue
            fi
            printf '%s' "$REMOVE_OUTPUT"
            echo ">>> 第 $DAY_ID 天已应用技术校对且校验通过，跳过"
            SKIPPED_COUNT=$((SKIPPED_COUNT + 1))
            continue
        fi
        echo ">>> 第 $DAY_ID 天已有应用标记，但教程校验或整站构建未通过，将重新处理"
        printf '%s\n%s\n' "${CHECK_OUTPUT:-}" "${BUILD_OUTPUT:-}"
    else
        echo ">>> 第 $DAY_ID 天等待应用 $REVIEW_REPORT"
    fi

    if [ ! -f "$REVIEW_REPORT" ]; then
        echo ">>> 技术校对报告不存在，无法修订，记录失败并继续：$REVIEW_REPORT" >&2
        FAILED_DAYS+=("$DAY_ID")
        continue
    fi

    BASE_MESSAGE="根据技术校对报告修订第 $day 天教程，只处理 $DAY_DIR。完整阅读 $TUTORIAL、$REVIEW_REPORT、当天代码、真实输出、图片及其生成脚本，并参考 $SKILL。你的任务是落实评审意见，不是重新写一篇评审，也不是全文润色。

先把报告三个小节中的每一条意见列为当天核对清单，逐条处理并保留对应关系，不得只处理容易修改的几条。【错误】必须修复其指出的技术问题；【存疑】必须结合代码、实验、官方文档或源码重新核实，再修正错误表述或补足必要边界；【建议】逐条评估，凡能提高准确性、可复现性或理解效果的都应落实，不采纳时必须给出具体技术理由，不能仅因它属于建议就跳过。最终回复按报告分级和序号说明每条的修改结果及验证依据。

以事实为准，不要机械照抄报告中的建议措辞。若核实后发现某条意见不成立，保留正确内容，并在最终回复中说明证据；不得为了迎合报告引入新错误。优先做与意见直接相关的最小修改，不顺手改变当天主线、结构、风格或其他无关内容。

可以修改当天 README.md，以及受同一意见影响的代码、配置、冻结输出和 images/ 下图片。正文论断、代码、命令、真实输出、图注和图中文字必须保持一致。修改代码后运行当天可行的构建和测试；需要更新真实输出时，必须用当天规定的命令重新生成，不得手工编造结果。若会覆盖仓库冻结产物，先在临时目录复现并核对，只有确实需要更新冻结产物时才写回。修改 SVG 时同步更新对应生成脚本（如果存在），实际渲染并查看受影响图片，确认技术关系正确且文字无重叠、溢出或裁切。外部依赖导致无法运行的部分要明确说明，不得伪称已验证。

$REVIEW_REPORT 是本次修订依据，处理期间必须原样保留，不要修改、删除或追加“已解决”内容；批处理脚本会在全部校验通过后删除它。修正文后，报告中的原文引用不再匹配是正常现象；不要恢复旧原文，也不要运行或依赖 tutorial_review_tools.py 的引用匹配来判断本次修订是否完成。不要修改其他日期的教程、总计划、校对生成脚本或本批处理脚本。

尽早保存修改并分段完成。全部意见处理完毕后运行 python3 $TUTORIAL_TOOL check $TUTORIAL 和 python3 $BUILD_TOOL，确保教程校验与整站构建通过。只有全部意见均已处理且两项检查通过后，才在 $TUTORIAL 末尾追加一行 $APPLY_MARKER（已存在则不要重复），用于断点续跑。不要执行 Git 提交或推送。"

    COMPLETED=0
    PREVIOUS_STATUS="无"
    PREVIOUS_LOG="无"
    CHECK_OUTPUT=""
    BUILD_OUTPUT=""
    for ((attempt = 1; attempt <= MAX_ATTEMPTS; attempt++)); do
        ATTEMPT_LOG="$LOG_DIR/day-$DAY_ID-attempt-$attempt.log"
        MESSAGE="$BASE_MESSAGE"
        if [ "$attempt" -gt 1 ]; then
            MESSAGE="$BASE_MESSAGE

上一次尝试未完成，不要重复相同操作。先读取上次日志、技术校对报告和当前文件，从断点继续。逐条核对哪些意见已经落实，保留正确修改，只处理遗漏、修改不正确或导致校验失败的部分。报告中的原文引用可能因上次修订而不再匹配，不要因此恢复旧文或改动报告，也不要重复修改同一内容。
上次 cannbot 退出码：$PREVIOUS_STATUS
上次日志：$PREVIOUS_LOG
上次校验或构建结果：
$CHECK_OUTPUT
$BUILD_OUTPUT"
        fi

        echo ">>> 第 $attempt/$MAX_ATTEMPTS 次尝试，日志：$ATTEMPT_LOG"
        cannbot run "${CANNBOT_OPTIONS[@]}" "$MESSAGE" 2>&1 | tee "$ATTEMPT_LOG"
        COMMAND_PIPE_STATUS=("${PIPESTATUS[@]}")
        CANNBOT_STATUS="${COMMAND_PIPE_STATUS[0]}"
        if [ "${COMMAND_PIPE_STATUS[1]}" -ne 0 ]; then
            echo ">>> 警告：日志写入失败，请检查磁盘空间和日志目录权限" >&2
        fi

        CHECK_OUTPUT=""
        BUILD_OUTPUT=""
        if ! grep -Fq "$APPLY_MARKER" "$TUTORIAL"; then
            CHECK_OUTPUT="缺少完成标记：$APPLY_MARKER"
        elif ! CHECK_OUTPUT="$(python3 "$TUTORIAL_TOOL" check "$TUTORIAL" 2>&1)"; then
            :
        elif BUILD_OUTPUT="$(python3 "$BUILD_TOOL" 2>&1)"; then
            if REMOVE_OUTPUT="$(remove_review_report "$REVIEW_REPORT" 2>&1)"; then
                printf '%s\n%s\n' "$CHECK_OUTPUT" "$BUILD_OUTPUT" | tee -a "$ATTEMPT_LOG"
                printf '%s' "$REMOVE_OUTPUT" | tee -a "$ATTEMPT_LOG"
                echo ">>> 第 $DAY_ID 天技术校对应用完成，校验和整站构建均通过，报告已删除"
                COMPLETED=1
                APPLIED_COUNT=$((APPLIED_COUNT + 1))
                break
            fi
            CHECK_OUTPUT="$CHECK_OUTPUT
报告删除失败：
$REMOVE_OUTPUT"
        fi
        printf '>>> 校验或构建结果：\n%s\n%s\n' "$CHECK_OUTPUT" "$BUILD_OUTPUT" | tee -a "$ATTEMPT_LOG"

        if [ "$CANNBOT_STATUS" -ne 0 ]; then
            echo ">>> 警告：cannbot 执行失败（退出码 $CANNBOT_STATUS），且技术校对尚未应用完成" >&2
        else
            echo ">>> 警告：cannbot 已退出，但修订后的教程尚未通过完整校验" >&2
        fi
        if [ "$CANNBOT_AUTO_APPROVE" -eq 0 ] && grep -q "The user rejected permission" "$ATTEMPT_LOG"; then
            echo ">>> 提示：检测到工具权限被拒绝。可调整权限配置，或在可信环境中使用 CANNBOT_AUTO_APPROVE=1 重跑这一天。" >&2
        fi

        PREVIOUS_STATUS="$CANNBOT_STATUS"
        PREVIOUS_LOG="$ATTEMPT_LOG"
        if [ "$attempt" -lt "$MAX_ATTEMPTS" ]; then
            echo ">>> 5 秒后重试"
            sleep 5
        fi
    done

    if [ "$COMPLETED" -eq 0 ]; then
        echo ">>> 警告：第 $DAY_ID 天连续 $MAX_ATTEMPTS 次均未完成，继续下一天" >&2
        FAILED_DAYS+=("$DAY_ID")
    fi
done

echo
if [ "${#FAILED_DAYS[@]}" -ne 0 ]; then
    echo ">>> 技术校对应用结束：本次完成 $APPLIED_COUNT 篇，跳过 $SKIPPED_COUNT 篇；失败日期：${FAILED_DAYS[*]}" >&2
    echo ">>> 失败详情见日志：$LOG_DIR" >&2
    exit 1
fi
if [ "$APPLIED_COUNT" -eq 0 ]; then
    echo ">>> 所有指定教程均已应用技术校对，跳过 $SKIPPED_COUNT 篇，无需重复处理"
else
    echo ">>> 技术校对应用完毕：本次完成 $APPLIED_COUNT 篇，跳过 $SKIPPED_COUNT 篇"
fi
echo ">>> 日志目录：$LOG_DIR"
