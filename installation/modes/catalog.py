"""Read and validate Workspace factory trees without following links or YAML imports."""

import json
import re
from dataclasses import dataclass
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
        if "skills_by_label" in entry:
            mapping = entry["skills_by_label"]
            require(
                entry["intent"] == "resume" and type(mapping) is dict and mapping,
                "Маршрут продолжения",
            )
            for label, skill in mapping.items():
                require(
                    isinstance(label, str)
                    and label.strip() == label
                    and label
                    and skill in skills,
                    "Метка задачи или навык",
                )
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


@dataclass
class Factory:
    mode: dict
    manifest: dict
    workers: dict
    namespace: str


class Tree:
    """Only read files in the fixed factory layout, never paths supplied by YAML."""

    def __init__(self, base, paths):
        self.base = base
        self.paths = paths
        self.used = set()

    def files(self, pattern):
        return sorted(
            p
            for p in self.paths
            if p.match(pattern) and len(p.parts) == len(pattern.split("/"))
        )

    def load(self, path, *keys):
        path = Path(path)
        require(path in self.paths, f"Нет файла {path}")
        self.used.add(path)
        try:
            data = yaml.load(
                (self.base / path).read_text(encoding="utf-8"), Loader=Loader
            )
            require(type(data) is dict, "Нужен объект YAML")
            if keys:
                require(data.keys() == set(keys), "Ожидаются поля " + ", ".join(keys))
            return data
        except (ValueError, TypeError, yaml.YAMLError) as exc:
            raise ValueError(f"{path}: {exc}") from exc

    def ordered(self, folder):
        seen = set()
        for path in self.files(folder + "/*.yaml"):
            number, sep, key = path.stem.partition("-")
            require(
                sep
                and re.fullmatch("[0-9]{2}", number)
                and number not in seen
                and NAME.fullmatch(key),
                f"Порядок раздела {path}",
            )
            seen.add(number)
            yield path, key.replace("-", "_")
        require(seen, f"Нет разделов {folder}")

    def project(self):
        rules = {}
        for path, key in self.ordered("workflow/rules"):
            require(key not in rules, f"Повтор правила {key}")
            rules[key] = self.load(path, key)[key]
            require(
                type(rules[key]) is str and rules[key].strip(), f"Пустое правило {key}"
            )
        steps = {}
        for path in self.files("workflow/*/*/plan.yaml"):
            _, group, name, _ = path.parts
            names([group])
            names([name])
            stage = self.load(path, "plan")
            stage.update(self.load(path.with_name("todo.yaml"), "checklist"))
            stage.update(self.load(path.with_name("artifacts.yaml"), "artifacts"))
            steps.setdefault(group, {})[name] = stage
        gitlab = {}
        for path in self.files("integrations/source/gitlab/*.yaml"):
            names([path.stem])
            gitlab.update(self.load(path, path.stem))
        telegram = Path("integrations/notifications/telegram")
        notifications = self.load(telegram / "messages.yaml")
        require("routes" not in notifications, "Маршруты задаются в routes.yaml")
        notifications["routes"] = self.load(telegram / "routes.yaml")
        require(gitlab, "Нет инструкций GitLab")
        project = dict(
            workspace=self.load("integrations/tracking/kaneo/workspace.yaml"),
            process=self.load(
                "workflow/coordination/process.yaml", "stages", "finished"
            ),
            workflows=self.load("workflow/routes.yaml"),
            rules=rules,
            stages=steps,
            gitlab=gitlab,
            notifications=notifications,
            **self.load("workflow/coordination/commands.yaml", "commands"),
        )
        require(project["workflows"] and steps, "Нет маршрутов или этапов")
        names(list(project["workflows"]))
        customers = Path("workflow/customers/customers.yaml")
        if customers in self.paths:
            project["customers"] = self.load(customers)
        return project

    def factory(self, path):
        manifest = self.load(
            "factory.yaml",
            "schemaVersion",
            "name",
            "description",
            "workerDefaults",
            "repositories",
            "x-workspace",
        )
        require(manifest["schemaVersion"] == "0.2.0", "Версия Open Factory Spec")
        require(
            manifest["repositories"] == [] and manifest["workerDefaults"] == {},
            "Репозитории и среду исполнения назначает Workspace",
        )
        require(
            manifest["name"] == "-".join(reversed(path)),
            "Имя агента не соответствует каталогу",
        )
        settings = manifest["x-workspace"]
        require(
            type(settings) is dict
            and settings.keys() == {"version", "triggers", "outputs"},
            "Проверь x-workspace",
        )
        roles, skills, workers = {}, {}, {}
        for role_file in self.files("access/roles/*/role.yaml"):
            role = role_file.parent.name
            names([role])
            item = self.load(role_file, "workerRole", "responsibilities")
            require(
                item["workerRole"]
                in {
                    "foreman",
                    "triage",
                    "spec",
                    "implement",
                    "review",
                    "verify",
                    "custom",
                }
                and item["responsibilities"].strip(),
                str(role_file),
            )
            roles[role] = item["responsibilities"]
            workers[role] = item["workerRole"]
            for skill in self.files(f"access/roles/{role}/skills/*.yaml"):
                value = self.load(skill)
                require(
                    skill.stem not in skills
                    and value.keys() <= {"description", "instructions", "stage"},
                    str(skill),
                )
                skills[skill.stem] = dict(role=role, **value)
        require(
            list(workers.values()).count("foreman") == 1,
            "Нужна ровно одна роль foreman",
        )
        texts = [
            self.load(p, "instructions")["instructions"]
            for p, _ in self.ordered("workflow/instructions")
        ]
        require(
            all(type(text) is str and text.strip() for text in texts),
            "Пустая инструкция",
        )
        runtime = self.load("integrations/runtime/profile.yaml")
        require(
            "mcphub" not in runtime, "MCPHub задаётся в integrations/tools/mcphub.yaml"
        )
        runtime.update(self.load("integrations/tools/mcphub.yaml", "mcphub"))
        spec = dict(
            **settings,
            id=manifest["name"],
            title=manifest["description"],
            team=self.load("access/team.yaml"),
            roles=roles,
            skills=skills,
            instructions="\n\n".join(texts),
            runtime=runtime,
        )
        if len(path) == 2:
            spec.update(self.project())
        extra = sorted(self.paths - self.used)
        require(not extra, f"Неизвестные YAML {extra}")
        return Factory(validate(spec), manifest, workers, "factory." + ".".join(path))


def factories(root=ROOT / "factories"):
    require(root.resolve() == root.absolute(), "Ссылка вместо каталога фабрик")
    files = set()
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            if path.name in {"knowledge", "sessions"}:
                continue
            require(not path.is_symlink(), f"Ссылка в фабрике {path}")
            if path.is_dir():
                pending.append(path)
            elif path.suffix.lower() in {".yaml", ".yml"}:
                require(path.is_file(), f"Ожидался файл {path}")
                files.add(path.relative_to(root))
    result = {}
    for manifest in sorted(p for p in files if p.name == "factory.yaml"):
        base = manifest.parent
        path = base.parts
        require(
            len(path) in (1, 2) and all(NAME.fullmatch(k) for k in path),
            f"Путь режима {base}",
        )
        owned = {p for p in files if p.is_relative_to(base)}
        try:
            factory = Tree(root / base, {p.relative_to(base) for p in owned}).factory(
                path
            )
            name = factory.mode["id"]
            require(name not in result, "Повтор агента " + name)
            result[name] = factory
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValueError(f"{base}: {exc}") from exc
        files -= owned
    require(not files, f"YAML вне фабрики {sorted(files)}")
    require(result, "Нет режимов")
    return result


def catalog(root=ROOT / "factories"):
    return {key: factory.mode for key, factory in factories(root).items()}
