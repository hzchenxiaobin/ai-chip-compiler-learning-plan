# 在线运行沙箱镜像:Python + numpy + LLVM/MLIR 工具链 + 运行代理。
# 由 docker-compose.yml 的 sandbox 服务使用(内网、无外联、限额)。
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 国内镜像源加速(Debian 与 PyPI)。
RUN sed -i -e 's|deb.debian.org|mirrors.ustc.edu.cn|g' \
           -e 's|security.debian.org|mirrors.ustc.edu.cn|g' \
        /etc/apt/sources.list.d/debian.sources

# 基础构建工具(cmake/make/gcc 等,教程中 74 处 cmake 调用)。
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential cmake ca-certificates curl gnupg git \
    && rm -rf /var/lib/apt/lists/*

# LLVM/MLIR 工具链(apt.llvm.org,自动选择可用最新大版本)。
# 教程重度依赖 mlir-opt/mlir-translate/llc/opt/clang(255 处带 -18 版本号)、
# FileCheck(llvm-N-tools)与 JIT 执行器(LLVM 24 已将 mlir-cpu-runner 改名 mlir-runner)。
RUN echo "deb [signed-by=/usr/share/keyrings/llvm.gpg] http://apt.llvm.org/trixie/ llvm-toolchain-trixie main" \
        > /etc/apt/sources.list.d/llvm.list \
    && curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key \
        | gpg --dearmor -o /usr/share/keyrings/llvm.gpg \
    && apt-get update \
    && V=$(apt-cache search --names-only '^mlir-[0-9]+-tools$' | awk '{print $1}' | grep -o '[0-9]\+' | sort -n | tail -1) \
    && echo "==> 使用 LLVM $V 工具链" \
    && apt-get install -y --no-install-recommends \
        llvm-$V llvm-$V-tools clang-$V mlir-$V-tools lld-$V \
    && rm -rf /var/lib/apt/lists/*

# 教程兼容层:
# 1) 81 个日课脚本硬编码作者 Mac 的 Homebrew LLVM 路径
#    (/opt/homebrew/opt/llvm/bin 与 /usr/local/opt/llvm/bin),两种前缀都提供;
# 2) 255 处带版本号调用(mlir-opt-18/mlir-opt-17/FileCheck-18/mlir-cpu-runner-18,
#    含 /usr/bin 绝对路径形式),统一软链到当前版本;
# 3) mlir-cpu-runner 在 LLVM 24 改名为 mlir-runner,做改名映射。
RUN set -eux; \
    P=$(ls -d /usr/lib/llvm-*/bin | head -1); \
    mkdir -p /opt/homebrew/opt/llvm/bin /usr/local/opt/llvm/bin; \
    for f in "$P"/*; do \
        b=$(basename "$f"); \
        for d in /usr/local/bin /usr/bin /opt/homebrew/opt/llvm/bin /usr/local/opt/llvm/bin; do \
            ln -sf "$f" "$d/$b"; \
            ln -sf "$f" "$d/$b-17"; \
            ln -sf "$f" "$d/$b-18"; \
        done; \
    done; \
    for n in mlir-cpu-runner mlir-cpu-runner-17 mlir-cpu-runner-18; do \
        for d in /usr/local/bin /usr/bin /opt/homebrew/opt/llvm/bin /usr/local/opt/llvm/bin; do \
            ln -sf "$P/mlir-runner" "$d/$n"; \
        done; \
    done

# 教程在 numpy 1.x 上冻结产出,保持一致。
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple "numpy<2"

# 非特权运行用户与工作目录。
RUN useradd -m -u 1000 runner \
    && mkdir -p /app /tmp/work \
    && chown -R runner:runner /tmp/work

COPY sandbox_agent.py /app/sandbox_agent.py
# 防御性权限:保证非特权用户可读(构建上下文可能带着 600 权限位)。
RUN chmod 0644 /app/sandbox_agent.py

USER runner
EXPOSE 8001
ENTRYPOINT ["python3", "/app/sandbox_agent.py"]
