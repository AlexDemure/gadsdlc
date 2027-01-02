"""Resolve a Development request against the caller's board and the Kestra registry."""

import concurrent.futures
import ipaddress
import json
import re

import observe as obs

ACTIONS = {
    "overview",
    "status",
    "diagnose",
    "resume",
    "change",
    "confirm",
    "history",
    "task",
}
NO_KEY = {"overview", "history", "task"}


def actor(settings, address):
    peer = str(ipaddress.IPv4Address(address))
    members = settings["employees"]
    obs.require(
        members and all(re.fullmatch(r"[a-z][a-z0-9_]{0,30}", k) for k in members)
    )
    # Resolve the current address on every call. No forwarded IP or login from the client.
    peers = json.loads(
        obs.call(
            "docker",
            "network",
            "inspect",
            settings["network"],
            "--format",
            "{{json .Containers}}",
        )
    )
    names = {
        p["Name"] for p in peers.values() if p["IPv4Address"].split("/")[0] == peer
    }
    matches = [(login, name) for login, name in members.items() if name in names]
    obs.require(len(matches) == 1)
    return matches[0]


def route(intent, data):
    if intent in {"overview", "status", "diagnose"}:
        return "read"
    if intent in {"history", "task"}:
        return "prepare" if data.get("skill") else "role_required"
    card = data["card"]
    if intent == "confirm":
        if card["labels"] != ["Постановка"] or not data.get("story"):
            return "wrong_target"
        return (
            "check_approval"
            if data.get("skill") == "lead-approve-requirements"
            else "role_required"
        )
    if intent == "change":
        return "assess_change"
    if card["status"] == "done":
        return "show_result"
    if card["status"] == "stories-open":
        return "select_task"
    if not card["assigned"]:
        return "assignment_required"
    if not data.get("skill"):
        return "role_required"
    return {"to-do": "check_start", "in-progress": "check_resume"}.get(
        card["status"], "check_status"
    )


def lookup(config, item):
    candidates = [
        c["history"]
        for c in config["cases"]
        if c["bindings"][0]["id"] == item["id"]
        and c["bindings"][0]["expected"]["number"] == item["number"]
    ]
    if not candidates:
        return {"story": item["number"], "phase": "UNREGISTERED"}
    obs.require(len(candidates) == 1 and candidates[0]["flow"] == "history")
    binding = candidates[0]
    phase, step = obs.execution_state(config, binding)
    return {
        "story": item["number"],
        "phase": phase,
        "step": step,
        "execution": binding["execution"],
    }


def registered(config):
    rows = [
        {"number": c["bindings"][0]["expected"]["number"], "id": c["bindings"][0]["id"]}
        for c in config.get("cases", [])
    ]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return list(pool.map(lambda row: lookup(config, row), rows))


def describe(runs):
    steps = {
        "wait_approve_plan": "согласование плана",
        "wait_allow_merge": "разрешение на слияние",
        "wait_merge": "слияние",
        "wait_allow_deploy": "разрешение на поставку",
        "development_backend": "Сервер",
        "development_frontend": "Веб",
        "quality_review": "ревью",
        "quality_acceptance": "приёмка",
        "delivery_deploy": "поставка",
        "delivery_release": "релиз",
    }
    groups = {}
    for run in runs:
        step = run.get("step")
        name = run["phase"] + ", " + steps.get(step, step or "без этапа")
        groups.setdefault(name, []).append(run["story"])
    return "\n".join(
        f"{name}. Истории " + ", ".join(str(n) for n in sorted(numbers))
        for name, numbers in groups.items()
    )


def handle(root, config, line):
    _, address, intent, key = line.split()
    obs.require(intent in ACTIONS and re.fullmatch("0|[1-9][0-9]{0,8}", key))
    obs.require((intent in NO_KEY) == (key == "0"))
    settings = json.loads((root / "observer.json").read_bytes())
    obs.require(settings["project"] == config["project"])
    login, container = actor(settings, address)
    data = obs.board(
        {**config, "employee": container, "member": login},
        {"observer": {"intent": intent, "number": int(key)}},
    )
    if "error" in data:
        obs.require(
            data["error"] in {"connect_kaneo", "card_unavailable", "parent_unavailable"}
        )
        return {"error": data["error"]}
    result = {"route": route(intent, data)}
    if result["route"] in {"prepare", "check_start", "check_resume", "check_approval"}:
        result["skill"] = data["skill"]
    for k in ("card", "story", "storyId", "children"):
        if k in data:
            result[k] = data[k]
    if data.get("stories"):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            result["runs"] = list(
                pool.map(lambda row: lookup(config, row), data["stories"])
            )
    if intent in {"resume", "confirm", "status", "change"} and data.get("storyId"):
        for path in (root / "lead").glob("[0-9]*.json"):
            proposal = json.loads(path.read_bytes())
            if (
                proposal["story"] != data["storyId"]
                or proposal["project"] != config["project"]
            ):
                continue
            version = proposal["version"]
            accepted = path.with_name(f"{proposal['number']}-v{version}.decision")
            digest = obs.sha(obs.pack(proposal))
            valid = (
                accepted.exists()
                and json.loads(accepted.read_bytes())["revision"] == digest
            )
            result["proposal"] = {
                "version": version,
                "number": proposal["number"],
                "approved": valid,
            }
            if (
                intent == "resume"
                and proposal.get("parent_revision")
                and not valid
                and data["card"]["number"] != proposal["number"]
            ):
                result["route"] = "awaiting_revision"
                result.pop("skill", None)
    if intent in {"diagnose", "change"}:
        # Keep user messages, identifiers and source files outside the reasoning worker.
        facts = {
            "intent": intent,
            "card": data["card"]["status"],
            "assigned": data["card"]["assigned"],
            "steps": [[r["phase"], r.get("step")] for r in result.get("runs", [])],
        }
        hint = obs.infer(
            config,
            "Ты наблюдатель. По состояниям карточки и процесса назови ближайшую проверку. "
            "Для change оцени необходимость сверки версии плана. Не придумывай причин, "
            "не давай согласий и не вызывай инструменты. Верни JSON с полем summary до 400 знаков на русском без U+00B7 и U+2014.\n"
            + obs.pack(facts).decode(),
        )["summary"]
        obs.require(isinstance(hint, str) and 1 <= len(hint.strip()) <= 800)
        result["advice"] = (
            " ".join(hint.split()).replace(chr(183), ",").replace(chr(8212), "-")
        )
        result["effort"] = "high"
    return result
