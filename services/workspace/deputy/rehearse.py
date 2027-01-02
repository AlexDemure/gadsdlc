"""Register a reviewed local archive bundle and start one Kestra execution."""

import argparse
import fcntl
import json
import os
import re
import tempfile
import time
from pathlib import Path

import archive
import observe as obs

require = obs.require


def register(root, config, folder):
    plan = archive.load(folder / "plan.json")
    require(
        set(plan)
        == {
            "prefix",
            "plan",
            "series",
            "parent",
            "image",
            "targets",
            "count",
            "developer",
            "qa",
            "digests",
            "expires",
        }
    )
    require(re.fullmatch("[a-z][a-z0-9_-]{0,40}", plan["series"]))
    require(re.fullmatch("sha256:[a-f0-9]{64}", plan["image"]))
    require(plan["plan"].strip() and plan["expires"] > time.time())
    require(type(plan["count"]) is int and plan["count"] > 0)
    names = {"check.py", "source.zip", "study.zip"}
    require(set(plan["digests"]) == names)
    files = {}
    for name in names:
        path = folder / name
        require(not path.is_symlink() and path.is_file())
        files[name] = path.read_bytes()
        require(obs.sha(files[name]) == plan["digests"][name])
    modules = archive.source(files["source.zip"], plan["prefix"])
    require(1 <= len(plan["targets"]) <= 2 and set(plan["targets"]) <= set(modules))
    cards = obs.board(config)
    for role, expected in [("developer", "developer-backend"), ("qa", "qa-check")]:
        matches = [
            {"id": key, "expected": c}
            for key, c in cards.items()
            if c["number"] == plan[role] and c["assigned"]
        ]
        require(len(matches) == 1)
        plan[role] = matches[0]
        require(obs.skill(config, matches[0])["proof"]["skill"] == expected)
    plan["developer_skill"] = "developer-backend"
    plan.update({k: config[k] for k in ("project", "member", "model", "executor")})
    key = obs.sha(obs.pack(plan))
    base = root / "archives"
    series = base / plan["series"]
    series.mkdir(parents=True, exist_ok=True)
    with (series / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = series / "current"
        prev = current.read_text().strip() if current.exists() else None
        dest = base / key
        if prev == key:
            require(archive.load(dest / "permit.json") == plan)
            return key
        require(plan["parent"] == prev)
        with tempfile.TemporaryDirectory(dir=base) as temp:
            target = Path(temp) / "bundle"
            target.mkdir()
            for name, raw in files.items():
                path = target / name
                path.write_bytes(raw)
                path.chmod(0o644)
            obs.save(target / "permit.json", plan)
            target.rename(dest)
        new = series / "next"
        new.write_text(key)
        new.replace(current)
        return key


def launch(root, config, assignment):
    require(re.fullmatch("[a-f0-9]{64}", assignment))
    bundle = root / "archives" / assignment
    p = archive.load(bundle / "permit.json")
    require(obs.sha(obs.pack(p)) == assignment)
    archive.current(root / "archives" / p["series"], assignment, p)
    receipt = bundle / "launched.json"
    if receipt.exists():
        return archive.load(receipt)["execution"]
    require(not (bundle / "state.json").exists())
    with (bundle / "submit.claim").open("x") as claim:
        claim.write(obs.now())
    result = json.loads(
        obs.call(
            "curl",
            "-fsS",
            "--max-time",
            "20",
            "--netrc-file",
            config["netrc"],
            "-F",
            "assignment=" + assignment,
            config["api"] + "/factory.deputy/archive",
        )
    )
    require(
        result["flowId"] == "archive"
        and result["namespace"] == "factory.deputy"
        and result["inputs"] == {"assignment": assignment}
    )
    obs.save(receipt, {"execution": result["id"]})
    return result["id"]


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--launch", action="store_true")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    cfg = archive.load(base / "grant.json")
    key = register(base, cfg, args.folder)
    print(key, flush=True)
    if args.launch:
        print(launch(base, cfg, key))
