"""One YAML document per Workspace mode. No imports, includes or executable tags."""

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
NAME = re.compile("[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Loader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        require(not self.check_event(yaml.AliasEvent), "YAML aliases are not accepted")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        require(
            len(result) == len(node.value) and all(type(k) is str for k in result),
            "Повтор или неверный тип ключа YAML",
        )
        return result


def read(path):
    return json.loads(path.read_text())


def names(values):
    require(
        type(values) is list
        and all(type(v) is str and NAME.fullmatch(v) for v in values)
        and len(values) == len(set(values)),
        f"Неверный список имён {values}",
    )
    return set(values)


def stages(mode):
    return {
        group + "." + key: stage
        for group, parts in mode.get("stages", {}).items()
        for key, stage in parts.items()
    }


def validate(mode):
    mandatory = {
        "id",
        "version",
        "title",
        "triggers",
        "roles",
        "team",
        "instructions",
        "skills",
        "runtime",
        "outputs",
    }
    require(
        mandatory
        <= mode.keys()
        <= mandatory
        | {
            "workspace",
            "rules",
            "commands",
            "process",
            "workflows",
            "stages",
            "gitlab",
            "customers",
            "notifications",
        },
        "Проверь поля режима",
    )
    require(type(mode["version"]) is int and mode["version"] == 1, "Версия режима")
    names([mode["id"]])
    require(
        len(mode["id"]) <= 63
        and mode["title"].strip()
        and mode["instructions"].strip(),
        "Проверь название и инструкции",
    )
    require(
        mode["triggers"] and names(mode["triggers"]) <= {"manual", "schedule", "event"},
        "Способы запуска",
    )
    names(mode["outputs"])
    roles = names(list(mode["roles"]))
    skills = mode["skills"]
    names(list(skills))
    steps = stages(mode)
    for name, part in steps.items():
        for key in name.split("."):
            names([key])
        require(
            part["plan"].strip() and part["artifacts"].strip() and part["checklist"],
            name,
        )
        for items in part["checklist"].values():
            require(
                type(items) is list and items and all(item.strip() for item in items),
                name,
            )
    for cmd, item in skills.items():
        require(
            item["role"] in roles
            and cmd.startswith(item["role"] + "-")
            and item["description"].strip(),
            cmd,
        )
        if "stage" in item:
            require(item["stage"] in steps, cmd)
    for login, member in mode["team"].items():
        require(
            re.fullmatch("[a-z][a-z0-9_]{0,30}", login)
            and member["roles"]
            and names(member["roles"]) <= roles,
            login,
        )
        for cmd in names(member["skills"]):
            require(
                cmd in skills and skills[cmd]["role"] in member["roles"],
                login + " / " + cmd,
            )
    phrases = set()
    for entry in mode.get("commands", []):
        if "skill" in entry:
            require(entry["skill"] in skills, entry["skill"])
        for phrase in entry["phrases"]:
            key = phrase.strip().casefold()
            require(key and key not in phrases, "Повтор команды")
            phrases.add(key)
    for path in mode.get("workflows", {}).values():
        require(
            type(path) is list
            and path
            and set(path) <= steps.keys()
            and len(path) == len(set(path)),
            "Этапы процесса",
        )
    ws = mode.get("workspace")
    if ws:
        require(ws["id"].strip() and ws["boards"] and ws["columns"], "Пространство")
        names(list(ws["columns"]))
        for key, column in ws["columns"].items():
            require(type(column["final"]) is bool and column["title"].strip(), key)
        ids = set()
        for code, board in ws["boards"].items():
            require(
                re.fullmatch("[A-Z][A-Z0-9_]*", code)
                and board["id"].strip()
                and board["id"] not in ids,
                code,
            )
            ids.add(board["id"])
            require(
                board["columns"] and names(board["columns"]) <= ws["columns"].keys(),
                code,
            )
    if "process" in mode:
        process = mode["process"]
        sequence = process["stages"]
        require(sequence and process["finished"]["action"].strip(), "Пустой процесс")
        names([s["id"] for s in sequence])
        names([s["result"] for s in sequence])
        require(len({s["label"] for s in sequence}) == len(sequence), "Повтор шага")
        for s in sequence + [process["finished"]]:
            require(
                s["action"].strip() and (not ws or s["status"] in ws["columns"]),
                "Статус этапа",
            )
    for route, channel in mode.get("notifications", {}).get("routes", {}).items():
        names([route])
        if channel["recipient"] is not None:
            names([channel["recipient"]])
            require(re.fullmatch("-100[0-9]+", channel["chatId"]), "Telegram chat")
    for key, client in mode.get("customers", {}).items():
        names([key])
        if "assets" in client:
            require(type(client["assets"]) is int and client["assets"] > 0, key)
    runtime = mode["runtime"]
    names(runtime.get("mcphub", []))
    require(
        all(
            k in {"worktrees", "knowledge", "vpn", "rtk"} and type(v) is bool
            for k, v in runtime.items()
            if k != "mcphub"
        ),
        "Профиль",
    )
    return mode


def catalog(root=ROOT / "factories"):
    result = {}
    agents = set()

    for p in sorted(root.rglob("*.yaml")):
        try:
            path = p.relative_to(root).with_suffix("").parts
            require(
                p.resolve() == p.absolute()
                and len(path) in (1, 2)
                and all(NAME.fullmatch(k) for k in path),
                "Путь режима",
            )
            mode = validate(yaml.load(p.read_text(), Loader=Loader))
            require(
                "-".join(path) == mode["id"] and mode["id"] not in agents,
                "Имя файла или агента",
            )
            require(
                ("workspace" in mode) == (len(path) == 2),
                "Для проектного режима укажи пространство",
            )
            result[mode["id"]] = mode
            agents.add(mode["id"])
        except (ValueError, TypeError, KeyError, AttributeError, yaml.YAMLError) as exc:
            raise ValueError(f"{p.name}: {exc}") from exc
    require(result, "Нет режимов")
    return result
