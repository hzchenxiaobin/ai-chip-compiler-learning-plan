#!/usr/bin/env python3
"""沙箱运行代理:在隔离容器内执行日课源码。

接口(仅容器内网,无外联):
  POST /run            {"zip": "releases/<commit>/downloads/day-NNN-source.zip",
                        "timeout": 240}   → 202 {"job_id": "..."} / 429 忙
  GET  /jobs/<id>?since=N                  → 增量输出与状态
  GET  /healthz                           → 存活探测

安全边界:
  - ZIP 必须位于只读资产卷(/app/var/public-assets)内,解包前做路径穿越校验;
  - 工作目录在 /tmp/work(tmpfs,exec),作业互不影响,结束后延迟清理;
  - 进程组隔离 + 看门狗强杀(超时),输出封顶 2MiB;
  - 并发上限 2(超出返回 429)。
"""
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "0.0.0.0"
PORT = 8001
ASSET_ROOT = "/app/var/public-assets"
WORK_ROOT = "/tmp/work"
MAX_CONCURRENT = 2
MAX_OUTPUT_BYTES = 2 * 1024 * 1024
DEFAULT_TIMEOUT = 240
JOB_TTL_SECONDS = 600
MAX_BODY_BYTES = 16 * 1024

_jobs: dict = {}
_lock = threading.Lock()
_slots = threading.BoundedSemaphore(MAX_CONCURRENT)


# ---------------------------------------------------------------------------
# 入口识别
# ---------------------------------------------------------------------------

def _cmake_command():
    return [
        "sh", "-c",
        "cmake -S . -B build -DCMAKE_BUILD_TYPE=Release "
        "&& cmake --build build -j 2 "
        "&& (ctest --test-dir build --output-on-failure || true) "
        "&& echo '--- 构建产物 ---' && (find build -maxdepth 1 -type f -perm -u+x -print || true)",
    ]


def _resolve_entry(workdir: str):
    """入口策略:浅层 run_all.sh > 单 Python 目录 > CMake 工程。"""
    run_all_dirs = []
    py_dirs = []
    cmake_dirs = []
    for dirpath, dirnames, filenames in os.walk(workdir):
        rel = os.path.relpath(dirpath, workdir)
        depth = 0 if rel == "." else rel.count(os.sep)
        if depth > 3:
            dirnames[:] = []
            continue
        dirnames[:] = [
            d for d in dirnames
            if d not in ("outputs", "__pycache__", ".git", "build")
        ]
        if "run_all.sh" in filenames:
            run_all_dirs.append((depth, dirpath))
            dirnames[:] = []
            continue
        pys = [f for f in filenames if f.endswith(".py")]
        if "CMakeLists.txt" in filenames:
            cmake_dirs.append((depth, dirpath))
        elif len(pys) == 1:
            py_dirs.append((depth, dirpath))
    if run_all_dirs:
        return ["bash", "run_all.sh"], min(run_all_dirs)[1]
    if py_dirs:
        d = min(py_dirs)[1]
        name = [f for f in os.listdir(d) if f.endswith(".py")][0]
        return ["python3", name], d
    if cmake_dirs:
        return _cmake_command(), min(cmake_dirs)[1]
    return None, workdir


# ---------------------------------------------------------------------------
# 作业执行
# ---------------------------------------------------------------------------

def _safe_extract(zip_path: str, dest: str):
    dest_real = os.path.realpath(dest)
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.infolist():
            name = member.filename.replace("\\", "/")
            parts = name.split("/")
            if name.startswith("/") or ".." in parts or not name:
                raise ValueError(f"不安全压缩成员: {member.filename}")
            target = os.path.realpath(os.path.join(dest, name))
            if target != dest_real and not target.startswith(dest_real + os.sep):
                raise ValueError(f"路径越界: {member.filename}")
        zf.extractall(dest)
        for member in zf.infolist():
            mode = (member.external_attr >> 16) & 0o777
            if mode & 0o111:
                path = os.path.join(dest, member.filename)
                if os.path.isfile(path):
                    os.chmod(path, mode)


def _sweep_jobs():
    now = time.time()
    with _lock:
        for job_id in [
            jid for jid, job in _jobs.items()
            if job.get("finished_at") and now - job["finished_at"] > JOB_TTL_SECONDS
        ]:
            _jobs.pop(job_id, None)


def _finish(job):
    job["finished_at"] = time.time()
    _slots.release()
    workdir = job.get("dir")
    if workdir:
        threading.Timer(
            120, lambda: shutil.rmtree(workdir, ignore_errors=True)
        ).start()


def _worker(job, zip_path, timeout):
    try:
        workdir = tempfile.mkdtemp(prefix="job-", dir=WORK_ROOT)
        job["dir"] = workdir
        try:
            _safe_extract(zip_path, workdir)
        except Exception as exc:  # noqa: BLE001 - 统一转为作业失败
            job["status"] = "failed"
            job["error"] = f"解包失败: {exc}"
            return
        entry, cwd = _resolve_entry(workdir)
        job["entry"] = " ".join(entry) if entry else None
        if entry is None:
            job["status"] = "failed"
            job["error"] = (
                "未找到可执行入口:该日无 run_all.sh、单 Python 脚本或 CMake 工程,"
                "请下载后按正文步骤操作"
            )
            return
        job["status"] = "running"
        job["started_at"] = time.time()
        env = dict(os.environ)
        env["HOME"] = cwd
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            entry, cwd=cwd,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, env=env, start_new_session=True,
        )
        timed_out = threading.Event()

        def _kill_at_deadline():
            timed_out.set()
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                proc.kill()

        watchdog = threading.Timer(timeout, _kill_at_deadline)
        watchdog.start()

        def _append(text: str):
            if not job["truncated"]:
                if len(job["output"]) + len(text) <= MAX_OUTPUT_BYTES:
                    job["output"] += text
                else:
                    job["truncated"] = True

        try:
            for raw in iter(proc.stdout.readline, b""):
                _append(raw.decode("utf-8", "replace"))
                if job["truncated"]:
                    break
            try:
                proc.stdout.close()
            except OSError:
                pass
            if job["truncated"]:
                _append(f"\n...[输出超过 {MAX_OUTPUT_BYTES // 1024} KiB,已截断并终止进程]...\n")
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    proc.kill()
            rc = proc.wait()
        finally:
            watchdog.cancel()
        job["exit_code"] = rc
        job["status"] = "timeout" if timed_out.is_set() else ("done" if rc == 0 else "failed")
    finally:
        _finish(job)


def start_job(zip_rel: str, timeout: int):
    zip_path = os.path.normpath(os.path.join(ASSET_ROOT, zip_rel))
    root_real = os.path.realpath(ASSET_ROOT)
    real = os.path.realpath(zip_path)
    if not (real == root_real or real.startswith(root_real + os.sep)) or not os.path.isfile(real):
        return None, (400, {"code": "BAD_ZIP_PATH", "message": "非法源码路径"})
    if not _slots.acquire(blocking=False):
        return None, (429, {"code": "SANDBOX_BUSY", "message": "沙箱忙,请稍后再试"})
    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id, "status": "pending", "entry": None, "error": None,
        "output": "", "output_len": 0, "exit_code": None, "truncated": False,
        "started_at": None, "finished_at": None, "dir": None,
    }
    with _lock:
        _jobs[job_id] = job
    threading.Thread(target=_worker, args=(job, real, timeout), daemon=True).start()
    return job_id, None


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 精简日志
        print("[agent] %s" % (fmt % args), flush=True)

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            return self._json(200, {"status": "ok"})
        if self.path.startswith("/jobs/"):
            _sweep_jobs()
            rest = self.path[len("/jobs/"):]
            job_id, _, query = rest.partition("?")
            since = 0
            for part in query.split("&"):
                if part.startswith("since="):
                    try:
                        since = max(0, int(part[6:]))
                    except ValueError:
                        since = 0
            job = _jobs.get(job_id)
            if job is None:
                return self._json(404, {"code": "NO_SUCH_JOB", "message": "作业不存在或已过期"})
            out = job.get("output", "")
            return self._json(200, {
                "job_id": job_id,
                "status": job["status"],
                "entry": job["entry"],
                "error": job["error"],
                "exit_code": job["exit_code"],
                "truncated": job["truncated"],
                "started_at": job["started_at"],
                "finished_at": job["finished_at"],
                "output_len": len(out),
                "output": out[since:] if since else out,
            })
        return self._json(404, {"code": "NOT_FOUND", "message": "未知路径"})

    def do_POST(self):
        if self.path != "/run":
            return self._json(404, {"code": "NOT_FOUND", "message": "未知路径"})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY_BYTES:
            return self._json(400, {"code": "BODY_INVALID", "message": "请求体无效"})
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._json(400, {"code": "BODY_INVALID", "message": "JSON 解析失败"})
        if not isinstance(body, dict) or not isinstance(body.get("zip"), str):
            return self._json(400, {"code": "BODY_INVALID", "message": "需要 zip 字段"})
        timeout = body.get("timeout", DEFAULT_TIMEOUT)
        try:
            timeout = max(30, min(int(timeout), 900))
        except (TypeError, ValueError):
            timeout = DEFAULT_TIMEOUT
        job_id, err = start_job(body["zip"], timeout)
        if err:
            return self._json(err[0], err[1])
        return self._json(202, {"job_id": job_id})


def main():
    os.makedirs(WORK_ROOT, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[agent] listening on {HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
