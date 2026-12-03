"""Atomically update one owned task in the shared status file."""
import argparse
import json
import os
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("task")
parser.add_argument("expected")
parser.add_argument("new")
parser.add_argument("evidence")
args = parser.parse_args()
path = Path(__file__).resolve().parents[2] / "任务状态.json"
lock_path = path.with_name(path.name + ".lock")
fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
try:
    state = json.loads(path.read_text(encoding="utf-8"))
    task = state["tasks"][args.task]
    if task["负责人"] != "后端/Codex" or task["状态"] != args.expected:
        raise RuntimeError("task ownership or state changed")
    task["状态"] = args.new
    task["阻塞原因"] = ""
    task["证据"].append(args.evidence)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)
    print(args.task, task["状态"])
finally:
    os.close(fd)
    lock_path.unlink()
