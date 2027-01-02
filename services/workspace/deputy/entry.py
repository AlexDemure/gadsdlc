"""Local client. Only the action and an optional board number leave the profile."""

import json
import re
import sys
import urllib.request


def query(args):
    if len(args) not in (1, 2) or not re.fullmatch("[a-z]+", args[0]):
        raise ValueError()
    number = args[1] if len(args) == 2 else "0"
    if not re.fullmatch("0|[1-9][0-9]{0,8}", number):
        raise ValueError()
    url = (
        "http://workspace-execution-development-1:8092/observer/"
        + args[0]
        + "/"
        + number
    )
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with client.open(url, timeout=110) as reply:
        return json.load(reply)


if __name__ == "__main__":
    try:
        answer = query(sys.argv[1:])
    except (OSError, ValueError):
        answer = {"error": "observer_unavailable"}
    print(json.dumps(answer, ensure_ascii=False))
    sys.exit(int("error" in answer))
