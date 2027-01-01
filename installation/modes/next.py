"""Read the current Kaneo description. Never approve or mutate a task."""

import json
import re
import sys
from pathlib import Path

ITEM = re.compile(r"^\s*[-*] \[([ xX])\] ([^\n]+?)\s*$", re.MULTILINE)
SPEC = json.loads(Path(__file__).with_name("process.json").read_text())
STAGES = [stage["label"] for stage in SPEC["stages"]]
ACTIONS = [stage["action"] for stage in SPEC["stages"] + [SPEC["finished"]]]


def next_step(card):
    head, marker, details = card.partition("## Для агента")
    versions = re.findall(r"^План v([1-9][0-9]*)$", head, re.MULTILINE)
    marks = [(key, x != " ") for x, key in ITEM.findall(head) if key in STAGES]
    if not marker or len(versions) != 1 or [k for k, _ in marks] != STAGES:
        raise ValueError("Сверить структуру и версию плана в Kaneo")
    completed = [done for _, done in marks]
    if sorted(completed, reverse=True) != completed:
        raise ValueError("Нарушена последовательность этапов")
    version = versions[0]
    if any(
        s["result"] == "approval" for s in SPEC["stages"][: sum(completed)]
    ) and not re.search(
        rf"^План v{version} утверждён[ ,]+\S+.*\d{{4}}-\d{{2}}-\d{{2}}\b",
        details,
        re.MULTILINE,
    ):
        raise ValueError("Сверить версию, автора и дату утверждения")
    for stage in SPEC["stages"][: sum(completed)]:
        if stage["result"] == "approval":
            continue
        if not re.search(
            rf"^{stage['result']} v{version} = \S.*$", details, re.MULTILINE
        ):
            raise ValueError("Проверить артефакт " + stage["result"])
    current = (SPEC["stages"] + [SPEC["finished"]])[sum(completed)]
    return current["action"] + " | v" + version + " | " + current["status"]


if __name__ == "__main__":
    try:
        print(next_step(sys.stdin.read()))
    except ValueError as exc:
        sys.exit(str(exc))
