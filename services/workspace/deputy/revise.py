"""Install a replacement proposal from a trusted host. Never approve it here."""

import argparse
import fcntl
import json
import os
import re
from pathlib import Path

import observe
import story

require = observe.require


def replace(root, config, number, expected, proposal):
    require(type(number) is int and number > 0)
    require(set(proposal) == {"source", "plan", "basis", "operator", "author"})
    require(all(isinstance(v, str) and v.strip() for v in proposal.values()))
    require(proposal["operator"] in ("lead", "delegated_simulation"))
    require(re.fullmatch("[a-f0-9]{64}", proposal["source"]))
    lead = root / "lead"
    with (lead / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = lead / f"{number}.json"
        old = story.load(path)
        require(
            old["number"] == number
            and old["project"] == config["project"]
            and old["lead"] == config["member"]
        )
        digest = observe.sha(observe.pack(old))
        if old.get("parent_revision") == expected and all(
            old.get(k) == v for k, v in proposal.items()
        ):
            return digest
        require(digest == expected and proposal["plan"].strip() != old["plan"].strip())
        snapshot = story.inspect(config, old)
        require(
            snapshot["status"] == "stories-open"
            and set(snapshot["children"]) == set(old["children"])
        )
        cases = [
            c
            for c in config.get("cases", [])
            if {b["id"] for b in c["bindings"]} == {old["story"], old["task"]}
        ]
        require(len(cases) == 1)
        ticket = cases[0]["history"]["ticket"]
        require(re.fullmatch("[a-f0-9]{64}", ticket))
        inbox = root.parent / "production" / "inbox"
        require(observe.sha((inbox / (ticket + ".json")).read_bytes()) == ticket)
        archive = lead / f"{number}-v{old['version']}.snapshot"
        if archive.exists():
            require(story.load(archive) == old)
        else:
            observe.save(archive, old)
        new = {
            k: old[k]
            for k in (
                "project",
                "story",
                "story_number",
                "lead",
                "task",
                "number",
                "owners",
                "children",
                "tag",
            )
        }
        new.update(
            proposal,
            version=old["version"] + 1,
            parent_revision=digest,
            supersedes=ticket,
            at=observe.now(),
        )
        require(story.load(path) == old)
        # Revoke before publication. A failed write must never resume the old flow.
        block = inbox / (ticket + ".superseded")
        if not block.exists():
            observe.save(block, {"number": number, "parent": digest})
        require(story.load(block)["number"] == number)
        observe.save(path, new)
        return observe.sha(observe.pack(new))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("number", type=int)
    parser.add_argument("proposal", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    print(
        json.dumps(
            {
                "revision": replace(
                    base,
                    story.load(base / "grant.json"),
                    args.number,
                    args.revision,
                    story.load(args.proposal),
                )
            }
        )
    )
