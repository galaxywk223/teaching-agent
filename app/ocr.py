"""本地 MinerU：识别扫描页。装在独立的 .mineru/ 里，不装也不影响其他功能。

安装：uv run python -m app.ocr
"""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import config
from .llm import AgentError

HOME = config.ROOT / ".mineru"
PYTHON = HOME / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
READY = HOME / "ready"
VERSION = "4.5.1"
COMMAND = "uv run python -m app.ocr"
LOCK = threading.Lock()         # 一次只识别一本，避免占满显存和内存


def installed():
    return READY.exists() and PYTHON.exists()


def environment(**extra):
    return os.environ | {"MINERU_HOME": str(HOME / "home"), "MINERU_TELEMETRY_DISABLED": "1",
                         "MINERU_UPDATE_CHECK_ENABLED": "false", "PYTHONUTF8": "1"} | extra


def stop(process):
    """MinerU 会开子进程，要连同子进程一起结束。"""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, 9)
    process.wait()


def recognize(pdf, pages, mode, cancelled, progress):
    """返回 {页码: 内容块}。识别过的页存在 data/ocr/，中断后重来会接着做。"""
    if not installed():
        raise AgentError(f"还没有安装 MinerU。请在项目目录运行：{COMMAND}")
    folder = config.DATA / "ocr" / f"{hashlib.sha256(Path(pdf).read_bytes()).hexdigest()[:16]}-{mode}"
    folder.mkdir(parents=True, exist_ok=True)

    def remaining():
        return [n for n in pages if not (folder / f"{n}.json").exists()]

    with LOCK:
        todo = remaining()
        if todo and not cancelled.is_set():
            progress(len(pages) - len(todo), len(pages))
            log = folder / "mineru.log"
            with log.open("wb") as output:
                process = subprocess.Popen(
                    [str(PYTHON), str(Path(__file__).with_name("ocr_worker.py")), str(pdf), str(folder), mode,
                     ",".join(map(str, todo))], stdout=output, stderr=output,
                    env=environment(MINERU_MODEL_SOURCE="local"), start_new_session=os.name != "nt",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                try:
                    while process.poll() is None and not cancelled.is_set():
                        time.sleep(0.5)
                        progress(len(pages) - len(remaining()), len(pages))
                finally:
                    stop(process)
            if not cancelled.is_set() and remaining():
                raise AgentError(f"MinerU 识别失败，详细信息在 {log}")
    if cancelled.is_set():
        return {}
    return {n: json.loads((folder / f"{n}.json").read_text(encoding="utf-8")) for n in pages}


def install():
    def run(*command, **extra):
        subprocess.run([str(c) for c in command], check=True, env=environment(**extra))
    print("安装 MinerU，需要约 1 GB 空间，下载时间取决于网络。", flush=True)
    READY.unlink(missing_ok=True)
    if not PYTHON.exists():
        run("uv", "venv", "--python", "3.12", HOME)
    run("uv", "pip", "install", "--python", PYTHON, f"mineru=={VERSION}")
    run(PYTHON.with_name("mineru-kit" + (".exe" if os.name == "nt" else "")), "models", "download", "--tier", "basic")
    READY.touch()
    print("安装完成。重新上传扫描版 PDF 即可识别，不需要重启程序。")


if __name__ == "__main__":
    try:
        install()
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        sys.exit(f"安装失败：{exc}\n检查网络后重新运行，已下载的部分不会重复下载。")
