"""Read the assigned board. A bound result may append one receipt to its own task."""

import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

import tomllib


def read_skill(profile, person, target, card, task, project, member):
    if (
        task["id"] != target["id"]
        or task["projectId"] != project
        or task["assigneeId"] != member
        or not card["assigned"]
        or task["number"] != card["number"]
        or task["status"] != card["status"]
        or target["expected"] != card
        or len(card["labels"]) != 1
    ):
        raise PermissionError("skill binding")
    label = card["labels"][0]
    if card["status"] == "stories-open" and label == "История":
        name = "lead-review"
    elif card["status"] in ("in-progress", "done"):
        process = json.loads((profile / "mode/process.json").read_bytes())
        name = process["skills_by_label"].get(label)
    else:
        raise PermissionError("stage")
    if (
        not isinstance(name, str)
        or not re.fullmatch("[a-z]+-[a-z-]+", name)
        or name not in person["skills"]
        or name.split("-")[0] not in person["roles"]
    ):
        raise PermissionError("skill role")
    path = profile / "skills" / name / "SKILL.md"
    if path.resolve() != profile.resolve() / "skills" / name / "SKILL.md":
        raise PermissionError("skill path")
    raw = path.read_bytes()
    if not 0 < len(raw) <= 32000 or not raw.startswith(f"---\nname: {name}\n".encode()):
        raise ValueError("skill content")
    return {
        "instructions": raw.decode(),
        "proof": {
            "task": task["number"],
            "label": label,
            "skill": name,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "tools": ["kaneo-whoami", "kaneo-list_tasks", "kaneo-get_task"],
        },
    }


def inspect_request(project, login, request, account, call):
    home = Path.home() / ".agents"
    team = json.loads((home / "team.json").read_bytes())
    person = next(
        p for p in team if p["login"] == login and p["email"] == account["email"]
    )
    mode = home / "mode"
    workspace = json.loads((mode / "workspace.json").read_bytes())
    if not any(b["id"] == project for b in workspace["boards"].values()):
        raise PermissionError("project")
    intent = request["intent"]
    if intent in ("task", "history"):
        data = {}
        name = "manager-create-" + intent
    else:
        cards = read_cards(project, account["id"], call, True)
        if intent == "overview":
            return {
                "stories": [
                    {"id": k, "number": c["number"]}
                    for k, c in cards.items()
                    if c["status"] == "stories-open" and c["labels"] == ["История"]
                ]
            }
        matches = [(k, c) for k, c in cards.items() if c["number"] == request["number"]]
        if len(matches) != 1:
            return {"error": "card_unavailable"}
        key, card = matches[0]
        task = call("kaneo-get_task", 201, taskId=key)
        if (
            task["id"] != key
            or task["number"] != card["number"]
            or task["projectId"] != project
            or task["status"] != card["status"]
            or task["assigneeId"] != card["owner"]
            or task["isSubtask"] != card["child"]
        ):
            raise PermissionError("card changed")
        data = {
            "card": {k: card[k] for k in ("number", "assigned", "labels", "status")}
        }
        data["card"]["taskId"] = key
        parent = None
        if card["child"] or card["status"] == "stories-open":
            links = call("kaneo-get_task_relations", 202, taskId=key)
            if card["child"]:
                parents = {
                    r["sourceTaskId"]
                    for r in links
                    if r["targetTaskId"] == key and r["relationType"] == "subtask"
                }
                if len(parents) != 1:
                    return {"error": "parent_unavailable"}
                parent = parents.pop()
            else:
                parent = key
                children = {
                    r["targetTaskId"]
                    for r in links
                    if r["sourceTaskId"] == key and r["relationType"] == "subtask"
                }
                if not children <= cards.keys():
                    return {"error": "card_unavailable"}
                data["children"] = {
                    cards[k]["number"]: cards[k]["status"] for k in sorted(children)
                }
        if parent:
            story = cards.get(parent)
            if (
                not story
                or story["status"] != "stories-open"
                or story["labels"] != ["История"]
            ):
                return {"error": "parent_unavailable"}
            data["story"] = story["number"]
            data["storyId"] = parent
            data["stories"] = [{"number": story["number"], "id": parent}]
        name = None
        if intent == "confirm":
            name = "lead-approve-requirements"
        elif intent == "resume" and card["assigned"] and len(card["labels"]) == 1:
            mapping = json.loads((mode / "process.json").read_bytes())[
                "skills_by_label"
            ]
            name = mapping.get(card["labels"][0])
    if name and name in person["skills"] and name.split("-")[0] in person["roles"]:
        if (
            not re.fullmatch("[a-z]+-[a-z-]+", name)
            or not (home / "skills" / name / "SKILL.md").is_file()
        ):
            raise PermissionError("skill")
        data["skill"] = name
    return data


def snapshot(project, member, binding=None, *, full=False):
    cfg = tomllib.loads((Path.home() / ".codex/config.toml").read_text())[
        "mcp_servers"
    ]["mcphub"]
    headers = {
        **cfg["http_headers"],
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    def rpc(method, params, number):
        msg = {"method": method, "jsonrpc": "2.0", "params": params}
        if number:
            msg["id"] = number
        with urllib.request.urlopen(
            urllib.request.Request(
                cfg["url"], data=json.dumps(msg).encode(), headers=headers
            ),
            timeout=15,
        ) as res:
            if res.headers.get("mcp-session-id"):
                headers["Mcp-Session-Id"] = res.headers["mcp-session-id"]
            if not number:
                return None
            if res.headers.get_content_type() == "text/event-stream":
                reply = json.loads(
                    next(line[6:] for line in res if line.startswith(b"data: "))
                )
            else:
                reply = json.load(res)
            return reply["result"]

    rpc(
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "board-observer", "version": "1"},
        },
        1,
    )
    rpc("notifications/initialized", {}, 0)

    def call(name, number, **args):
        reply = rpc("tools/call", {"name": name, "arguments": args}, number)
        if reply.get("isError"):
            if name == "kaneo-whoami" and any(
                "Personal authorization required" in part.get("text", "")
                for part in reply.get("content", [])
            ):
                raise ValueError("connect_kaneo")
            raise ValueError("MCP")
        return json.loads(reply["content"][0]["text"])

    query = json.loads(binding) if binding else {}
    try:
        account = call("kaneo-whoami", 2)
    except ValueError as exc:
        if set(query) == {"observer"} and str(exc) == "connect_kaneo":
            return {"error": "connect_kaneo"}
        raise
    if set(query) == {"observer"}:
        return inspect_request(project, member, query["observer"], account, call)
    if account["id"] != member:
        raise PermissionError("account")
    if binding:
        rule = query
        team = json.loads((Path.home() / ".agents/team.json").read_bytes())
        if set(rule) == {"skill_check"}:
            target = rule["skill_check"]
            person = next(p for p in team if p["email"] == account["email"])
            card = snapshot(project, member)[target["id"]]
            task = call("kaneo-get_task", 10, taskId=target["id"])
            return read_skill(
                Path.home() / ".agents", person, target, card, task, project, member
            )
        if set(rule) == {"story_check"}:
            scoped = rule["story_check"]
            person = next(p for p in team if p["email"] == account["email"])
            if "lead" not in person["roles"]:
                raise PermissionError("lead")
            story = call("kaneo-get_task", 10, taskId=scoped["story"])
            links = call("kaneo-get_task_relations", 11, taskId=scoped["story"])
            children = {
                link["targetTaskId"]
                for link in links
                if link["sourceTaskId"] == story["id"]
                and link["relationType"] == "subtask"
            }
            if (
                story["id"] != scoped["story"]
                or story["projectId"] != project
                or story["number"] != scoped["story_number"]
                or story["assigneeId"] != member
                or children != set(scoped["children"])
            ):
                raise PermissionError("story")
            cards = (
                None if scoped.get("event") else snapshot(project, member, full=True)
            )
            states = {}
            for n, key in enumerate(sorted(children), 12):
                if cards is None:
                    task = call("kaneo-get_task", n, taskId=key)
                    if (
                        task["id"] != key
                        or task["number"] != scoped["children"][key]
                        or task["projectId"] != project
                        or not task["isSubtask"]
                        or not task["assigneeId"]
                        or task["assigneeId"] != scoped["owners"][key]
                    ):
                        raise PermissionError("binding")
                    states[key] = task["status"]
                    continue
                task = cards[key]
                if (
                    task["number"] != scoped["children"][key]
                    or not task["child"]
                    or not task["owner"]
                    or task["owner"] != scoped["owners"][key]
                    or (key == scoped["task"] and task["labels"] != [scoped["tag"]])
                ):
                    raise PermissionError("scope")
                states[key] = task["status"]
            return {"status": story["status"], "children": states}
        person = next(p for p in team if p["email"] == account["email"])
        if person["login"] != rule["login"] or rule["role"] not in person["roles"]:
            raise PermissionError("role")
        task = call("kaneo-get_task", 200, taskId=rule["task"])
        links = call("kaneo-get_task_relations", 201, taskId=rule["task"])
        if (
            task["id"] != rule["task"]
            or task["projectId"] != project
            or task["assigneeId"] != member
            or task["status"] != "in-progress"
            or rule["path"] not in task["description"]
            or rule["marker"] not in task["description"]
            or not any(
                r["sourceTaskId"] == rule["story"]
                and r["targetTaskId"] == rule["task"]
                and r["relationType"] == "subtask"
                for r in links
            )
        ):
            raise PermissionError("task")
        if "receipt" in rule:
            note = rule["receipt"]

            def delivered():
                return any(
                    c["content"] == note
                    for c in call("kaneo-list_task_comments", 202, taskId=rule["task"])
                )

            if not delivered() and rule["post"]:
                call(
                    "kaneo-create_task_comment", 203, taskId=rule["task"], content=note
                )
            return {"delivered": delivered()}
    return read_cards(project, member, call, full)


def read_cards(project, member, call, full):
    data = {}
    for page in range(1, 101):
        reply = call(
            "kaneo-list_tasks",
            2 + page,
            projectId=project,
            limit=100,
            page=page,
            relatedPage=page,
        )
        for column in reply["data"]["columns"]:
            for t in column["tasks"]:
                if t["projectId"] != project:
                    raise PermissionError("project")
                data[t["id"]] = {
                    "number": t["number"],
                    "assigned": t["assigneeId"] == member,
                    "status": t["status"],
                    "labels": sorted(l["name"] for l in t["labels"]),
                }
                if full:
                    data[t["id"]].update(child=t["isSubtask"], owner=t["assigneeId"])
        p = reply["pagination"]
        if page >= max(p["totalPages"], p.get("relatedTotalPages", 0)):
            return data
    raise ValueError("incomplete snapshot")


if __name__ == "__main__":
    print(json.dumps(snapshot(*sys.argv[1:])))
