#!/usr/bin/python3
"""核对指定的 PDF。仅 --send 会调用桌面 DSP 工具，每个文件一次。"""

import argparse
import fcntl
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

DSP = Path("/usr/local/bin/dsp-print")
QUEUE = "DSP-Printer"
ENV = dict(
    os.environ, LC_ALL="C", DSP_PRINTER_NAME=QUEUE, DISPLAY="", WAYLAND_DISPLAY=""
)
STATE = Path.home() / ".local/state/expense-reimbursement"


def run(args, limit=20):
    return subprocess.run(
        args,
        check=False,
        env=ENV,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=limit,
        text=True,
        errors="replace",
    )


def ready():
    account = Path.home() / ".config/dsp-print/username"
    if not DSP.is_file() or not os.access(DSP, os.X_OK):
        raise ValueError("找不到桌面 DSP 工具")
    if not account.is_file() or not re.fullmatch(
        "[a-z0-9._-]{2,64}", account.read_text().strip()
    ):
        raise ValueError("请先在 DSP 工具中核对绑定")
    stat = run(["/usr/bin/lpstat", "-p", QUEUE, "-a", QUEUE])
    if (
        stat.returncode
        or f"{QUEUE} accepting requests" not in stat.stdout
        or "enabled since" not in stat.stdout
    ):
        raise ValueError("打印队列不可用，请检查 DSP-Printer")


def inspect(path):
    if path.suffix.lower() != ".pdf" or not path.is_file():
        raise ValueError(f"需要本地 PDF 文件 {path.name!r}")
    result = run(["/usr/bin/pdfinfo", path])
    m = re.search(r"^Pages:\s+(\d+)", result.stdout, re.MULTILINE)
    if (
        result.returncode
        or result.stderr.strip()
        or not m
        or not int(m[1])
        or not re.search(r"^Encrypted:\s+no", result.stdout, re.MULTILINE)
    ):
        raise ValueError(f"请检查损坏或加密的 PDF {path.name!r}")
    return int(m[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--send", action="store_true", help="按 DSP 默认设置发送，省略则预检"
    )
    parser.add_argument(
        "--reprint", action="store_true", help="用户明确要求重印曾发送过的文件时才用"
    )
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.send:
        ready()
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (
        tempfile.TemporaryDirectory(prefix="expense-dsp-") as tmp,
        (STATE / "lock").open("a") as lock,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        batch = {}
        total = 0
        for i, src in enumerate(args.files, 1):
            if not src.is_file() or src.suffix.lower() != ".pdf":
                raise ValueError(f"仅支持本地 PDF {src.name!r}")
            data = src.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest in batch:
                raise ValueError(f"同批文件内容重复，已停止 {src.name!r}")
            marker = STATE / digest
            dest = Path(tmp) / str(i) / src.name
            dest.parent.mkdir()
            dest.write_bytes(data)
            pages = inspect(dest)
            total += pages
            print(f"{i}. {src.name!r} · {pages} 页")
            if marker.exists():
                print("有历史记录", marker.read_text().strip())
                if args.send and not args.reprint:
                    raise ValueError("可能已打印，请先核实，未重复入队")
            batch[digest] = (dest, marker)
        print(f"共 {len(batch)} 个文件，{total} 页，按本机 DSP 默认设置各打印一份。")
        if not args.send:
            print("预检结束，未发送。")
            return
        for dest, marker in batch.values():
            when = datetime.now().isoformat(timespec="seconds")
            marker.write_text(when + " 已尝试，状态待核实\n")
            result = run([DSP, dest], 120)
            if result.returncode or "已提交打印" not in result.stdout:
                raise ValueError(
                    f"{dest.name!r} 未确认入队，停止后续文件。请先核查队列，勿自动重试"
                )
            marker.write_text(when + " DSP 工具报告提交成功\n")
            print("已提交至本机打印队列", repr(dest.name), flush=True)
        print("提交完成，请在打印机上核实出纸情况。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f"停止 · {error}")
