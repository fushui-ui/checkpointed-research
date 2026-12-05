"""Local research checkpoint index. No network, model calls, or scheduling."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@contextmanager
def locked(root):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".checkpoint.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError("Checkpoint locked; do not delete the lock until its owner is confirmed stopped")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "created_at": now()}))
        yield
    finally:
        lock.unlink()


def atomic_write(path, data):
    fd, temporary = tempfile.mkstemp(prefix=".checkpoint-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def file_record(value):
    path = Path(value).resolve(strict=True)
    if not path.is_file():
        raise ValueError("Not a file: " + str(path))
    return {"path": str(path), "sha256": digest(path)}


def read_record(value):
    name, start, end = value.rsplit(":", 2)
    start, end = int(start), int(end)
    record = file_record(name)
    count = len(Path(record["path"]).read_text(encoding="utf-8").splitlines())
    if not 1 <= start <= end <= count:
        raise ValueError("Invalid read range: " + value)
    return {**record, "start": start, "end": end}


def check_evidence(state):
    records = list(state["sources"])
    for unit in state["units"]:
        if unit["status"] == "done":
            records += [unit["result"]] + unit["reads"]
    drift = []
    for record in records:
        path = Path(record["path"])
        if not path.is_file() or digest(path) != record["sha256"]:
            drift.append(record["path"])
    if drift:
        raise ValueError("Evidence missing or changed: " + ", ".join(sorted(set(drift))))


def summary(state):
    pending = next((u for u in state["units"] if u["status"] == "pending"), None)
    last = next((u for u in reversed(state["units"]) if u["status"] == "done"), None)
    return {"objective": state["objective"], "status": state["status"],
            "revision": state["revision"], "done": sum(u["status"] == "done" for u in state["units"]),
            "total": len(state["units"]), "last_confirmed_result": last["result"] if last else None,
            "next_unit": {k: pending[k] for k in ("id", "task", "acceptance")} if pending else None,
            "budget": state["budget"], "quota_remaining": "unknown"}


def run(args):
    root = Path(args.state_dir).resolve()
    path = root / "checkpoint.json"
    if args.command in ("status", "verify"):
        state = read_json(path)
        if args.command == "verify":
            check_evidence(state)
        return {"checkpoint": str(path), "evidence_checked": args.command == "verify", **summary(state)}
    with locked(root):
        if args.command == "init":
            if path.exists():
                raise ValueError("Checkpoint already exists; use status instead of overwriting")
            plan = read_json(args.plan)
            if not isinstance(plan.get("objective"), str) or not plan["objective"].strip():
                raise ValueError("A nonempty objective is required")
            units = plan.get("units")
            if not isinstance(units, list) or not units:
                raise ValueError("A nonempty units list is required")
            ids = set()
            clean = []
            for unit in units:
                uid = unit.get("id", "")
                if not isinstance(uid, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", uid) or uid in ids:
                    raise ValueError("Unit IDs must be unique ASCII identifiers")
                if any(not isinstance(unit.get(k), str) or not unit[k].strip() for k in ("task", "acceptance")):
                    raise ValueError("Every unit needs task and acceptance")
                ids.add(uid)
                clean.append({k: unit[k] for k in ("id", "task", "acceptance")} | {"status": "pending"})
            budget = plan.get("budget", {})
            if not isinstance(budget, dict):
                raise ValueError("budget must be an object")
            sources = plan.get("sources", [])
            if not isinstance(sources, list) or any(not isinstance(s, str) or not Path(s).is_absolute() for s in sources):
                raise ValueError("sources must contain absolute file paths")
            state = {"schema": 1, "objective": plan["objective"], "status": "active", "revision": 0,
                     "updated_at": now(), "budget": budget, "sources": [file_record(s) for s in sources],
                     "reading_attestation": "Caller-declared; hashing is not proof of model reading or understanding",
                     "units": clean}
            atomic_write(path, state)
            return summary(state)
        state = read_json(path)
        check_evidence(state)
        if args.command == "set-status":
            if state["status"] == "completed":
                raise ValueError("Completed research cannot be reactivated; define a new scope")
            state["status"] = args.value
        elif args.command == "commit":
            unit = next((u for u in state["units"] if u["id"] == args.unit), None)
            if unit is None:
                raise ValueError("Unknown unit")
            result = file_record(args.result)
            if not Path(result["path"]).read_text(encoding="utf-8").strip():
                raise ValueError("Result must be a nonempty UTF-8 text file")
            reads = sorted([read_record(s) for s in args.read], key=lambda r: (r["path"], r["start"], r["end"]))
            if not reads:
                raise ValueError("At least one declared source read is required")
            if unit["status"] == "done":
                if unit["result"] == result and unit["reads"] == reads:
                    return {"idempotent": True, **summary(state)}
                raise ValueError("Completed unit differs; retain it and explicitly revise research scope")
            if state["status"] != "active":
                raise ValueError("Research is not active")
            if unit != next(u for u in state["units"] if u["status"] == "pending"):
                raise ValueError("Commit the first pending unit; do not skip the recorded order")
            unit.update(status="done", result=result, reads=reads, completed_at=now())
            if all(u["status"] == "done" for u in state["units"]):
                state["status"] = "completed"
        state["revision"] += 1
        state["updated_at"] = now()
        atomic_write(path, state)
        return summary(state)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init", "status", "verify", "commit", "set-status"])
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--plan")
    parser.add_argument("--unit")
    parser.add_argument("--result")
    parser.add_argument("--read", action="append", default=[])
    parser.add_argument("--value", choices=["active", "paused"])
    args = parser.parse_args()
    if args.command == "init" and not args.plan:
        parser.error("init requires --plan")
    if args.command == "commit" and (not args.unit or not args.result):
        parser.error("commit requires --unit and --result")
    if args.command == "set-status" and not args.value:
        parser.error("set-status requires --value")
    try:
        print(json.dumps(run(args), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
