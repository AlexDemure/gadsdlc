"""Approval belongs to the host operator. The scheduled endpoint only reads decisions."""

import argparse
import fcntl
import json
import os
import re
import subprocess
from pathlib import Path

import observe

require = observe.require


def load(path):
    require(not path.is_symlink())
    return json.loads(path.read_bytes())


def inspect(config, record, *, event=False):
    require(
        config["project"] == record["project"] and config["member"] == record["lead"]
    )
    require(type(record["number"]) is int and record["number"] > 0)
    require(type(record["version"]) is int and record["version"] > 0)
    require(isinstance(record["plan"], str) and record["plan"].strip())
    require(record["story"] != record["task"])
    require(record["children"].get(record["task"]) == record["number"])
    require(len(set(record["children"].values())) == len(record["children"]))
    return observe.board(
        config,
        {
            "story_check": {
                k: record[k]
                for k in ("story", "task", "children", "story_number", "owners", "tag")
            }
            | {"event": event}
        },
    )


def stage(record, snapshot, decision):
    if not decision:
        return "awaiting_lead"
    if decision["revision"] != observe.sha(observe.pack(record)):
        return "changed"
    if snapshot["status"] != "stories-open":
        return "changed"
    children = snapshot["children"]
    if set(children) != set(record["children"]):
        return "changed"
    if children[record["task"]] != "done":
        return "requirements"
    if "in-progress" in children.values():
        return "working"
    if "to-do" in children.values():
        return "queued"
    if set(children.values()) == {"done"}:
        return "review"
    return "changed"


def decide(root, config, command, digest):
    match = re.fullmatch(r"Подтверди задачу №([1-9][0-9]*)", command)
    require(match and re.fullmatch("[0-9a-f]{64}", digest))
    number = int(match[1])
    folder = root / "lead"
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = folder / f"{number}.json"
        record = load(path)
        require(
            record["number"] == number and observe.sha(observe.pack(record)) == digest
        )
        actor = record["operator"]
        require(actor in ("lead", "delegated_simulation") and record["basis"].strip())
        dest = folder / f"{number}-v{record['version']}.decision"
        if dest.exists():
            receipt = load(dest)
            require(receipt["revision"] == digest)
            return receipt
        snapshot = inspect(config, record)
        require(snapshot["status"] == "stories-open")
        require(set(snapshot["children"]) == set(record["children"]))
        require(snapshot["children"][record["task"]] in ("in-progress", "done"))
        require(load(path) == record)
        receipt = {
            "command": command,
            "revision": digest,
            "operator": actor,
            "basis": record["basis"],
            "at": observe.now(),
            "version": record["version"],
            "project": record["project"],
            "story": record["story"],
            "task": record["task"],
        }
        observe.save(dest, receipt)
        return receipt


def watch(root, config, number=None):
    result = {}
    paths = (
        sorted((root / "lead").glob("[0-9]*.json"))
        if number is None
        else [root / "lead" / f"{number}.json"]
    )
    for path in paths:
        try:
            record = load(path)
            require(path.stem == str(record["number"]))
            snapshot = inspect(config, record, event=number is not None)
            dest = path.with_name(f"{record['number']}-v{record['version']}.decision")
            status = stage(record, snapshot, load(dest) if dest.exists() else None)
            binding = {record["story"], record["task"]}
            matches = [
                case
                for case in config.get("cases", [])
                if {x["id"] for x in case["bindings"]} == binding
            ]
            if config.get("cases") is not None:
                require(len(matches) == 1)
            phase = ""
            step = ""
            if matches:
                phase, step = observe.execution_state(config, matches[0]["history"])
                if phase == "FAILED" and status not in ("changed", "awaiting_lead"):
                    status = "blocked"
                elif (phase, step) == (
                    "PAUSED",
                    "wait_approve_plan",
                ) and status not in ("changed", "awaiting_lead"):
                    status = "awaiting_dispatch"
            result[path.stem] = {
                "stage": status,
                "story": record["story_number"],
                "phase": phase,
                "step": step,
                "version": record["version"],
                "tasks": {
                    str(record["children"][key]): value
                    for key, value in snapshot["children"].items()
                    if key in record["children"]
                },
            }
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
            result[path.stem] = {"stage": "changed"}
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("command")
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    print(
        json.dumps(
            decide(base, load(base / "grant.json"), args.command, args.revision),
            ensure_ascii=False,
        )
    )
