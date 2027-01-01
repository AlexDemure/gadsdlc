"""Compile site settings and the per-user files consumed by the agent clients."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

from catalog import ROOT, catalog, read, require, stages

SITE = ROOT / ".site"
ROSTER = ROOT / "configuration/users.json"


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def build(out):
    users = {u["login"]: u for u in read(ROSTER)}
    agents = {}
    routes = set()
    for key, spec in catalog().items():
        name = spec["id"]
        conf = out / name / "configuration"
        team = []
        for login, member in spec["team"].items():
            require(login in users, "Нет сотрудника " + login)
            if users[login]["active"]:
                team.append({"login": login, "tags": member.get("tags", [])})
        if not team:
            continue
        flags = spec["runtime"].copy()
        dump(conf / "mcphub.json", flags.pop("mcphub", []))
        selected = []
        for route, data in spec.get("notifications", {}).get("routes", {}).items():
            require(route not in routes, "Повтор маршрута " + route)
            routes.add(route)
            dump(
                conf / "routes" / route / "notifications.json", dict(data, route=route)
            )
            if data["recipient"]:
                selected.append(route)
        for client, info in spec.get("customers", {}).items():
            if "assets" in info:
                folder = conf / "assets" / client
                dump(folder / "resources.json", info["resources"])
                (folder / "assets.env").write_text(f"ASSETS_PROJECT={info['assets']}\n")
        if "workspace" in spec:
            dump(conf / "workspace.json", spec["workspace"])
        dump(conf / "team.json", team)
        logins = [u["login"] for u in team]
        dump(conf / "access.json", logins)
        dump(
            conf / "profile.json",
            dict(
                mode=key,
                agent=name,
                title=spec["title"],
                routes=sorted(selected),
                **flags,
            ),
        )
        agents[name] = (
            logins,
            "/workspace/worktrees" if flags.get("worktrees") else "/workspace/personal",
        )
    require(agents, "Нет активных назначений")
    return agents


def template(agents):
    body = """terraform {
  required_providers {
    coder = {
      source = "coder/coder"
      version = "2.20.0"
    }
  }
}
data "coder_provisioner" "me" {}
data "coder_workspace" "me" {}
data "coder_workspace_owner" "me" {}
"""
    for name, (logins, folder) in agents.items():
        body += f'''
resource "coder_agent" "{name}" {{
  count = contains({json.dumps(logins)}, data.coder_workspace_owner.me.name) ? 1 : 0
  arch = data.coder_provisioner.me.arch
  os = data.coder_provisioner.me.os
  dir = "{folder}"
}}
resource "terraform_data" "{name}" {{
  count = length(coder_agent.{name}) * data.coder_workspace.me.start_count
  input = coder_agent.{name}[count.index].id
}}
'''
    return body


def publish():
    import fcntl

    SITE.mkdir(exist_ok=True)
    with (
        (SITE / "modes.lock").open("a") as lock,
        tempfile.TemporaryDirectory(dir=SITE) as tmp,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX)
        stage = Path(tmp) / "modes"
        agents = build(stage)
        (stage / "main.tf").write_text(template(agents))
        active = SITE / "modes"
        if active.exists():
            active.rename(Path(tmp) / "old")
        try:
            stage.rename(active)
        except OSError:
            if (Path(tmp) / "old").exists():
                (Path(tmp) / "old").rename(active)
            raise


def guide(stage):
    lines = [stage["plan"], "", "## Чек-лист"]
    for heading, items in stage["checklist"].items():
        lines.extend(["", f"### {heading}", "", *["- [ ] " + item for item in items]])
    lines.extend(["", "## Артефакты", "", stage["artifacts"]])
    return "\n".join(lines)


def profile(conf, dest, login):
    cfg = read(conf / "profile.json")
    users = {u["login"]: u for u in read(ROSTER) if u["active"]}
    spec = catalog()[cfg["mode"]]
    require(
        login in users
        and login in read(conf / "access.json")
        and cfg["agent"] == spec["id"],
        "Нет назначения",
    )
    member = spec["team"][login]
    files = dest / "mode"
    skills = dest / "skills"
    for folder in (files, skills):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
    dump(dest / "profile.json", cfg)
    dump(
        dest / "team.json",
        [
            {
                **m,
                **{k: users[m["login"]].get(k) for k in ("name", "email", "telegram")},
                "roles": spec["team"][m["login"]]["roles"],
                "skills": spec["team"][m["login"]]["skills"],
            }
            for m in read(conf / "team.json")
            if m["login"] in users
        ],
    )
    intro = [
        f"# {spec['title']}",
        f"Сотрудник {login}. Роли {', '.join(member['roles'])}. Команды {' '.join('/' + s for s in member['skills'])}.",
        "Используй только назначенные команды. Проверь доступ в сервисе. К БД только чтение. Внешние отправки только по поручению. Не изменяй общие исходники в /workspace/gitlab.",
        spec["instructions"],
        *[spec["roles"][r] for r in member["roles"]],
    ]
    info = []
    if "workspace" in spec:
        ws = spec["workspace"]
        dump(files / "workspace.json", ws)
        intro.append(
            "Пространство "
            + ws["id"]
            + ". Доски "
            + ", ".join(k + " " + b["name"] for k, b in ws["boards"].items())
            + ". Сверь ID и статусы с /home/node/.agents/mode/workspace.json."
        )
    for group in ("rules", "gitlab", "notifications"):
        lines = [
            f"## {k}\n\n{v}"
            for k, v in spec.get(group, {}).items()
            if isinstance(v, str)
        ]
        if lines:
            (files / (group + ".md")).write_text("\n\n".join(lines) + "\n")
            info.append(group + ".md")
    if "customers" in spec:
        dump(files / "customers.json", spec["customers"])
        info.append("customers.json")
    if "gitlab" in spec:
        shutil.copyfile(
            Path(__file__).with_name("find_branches.py"), files / "find_branches.py"
        )
    if "commands" in spec:
        commands = [
            c
            for c in spec["commands"]
            if "skill" not in c or c["skill"] in member["skills"]
        ]
        intro.append(
            "Команды текущей роли\n"
            + "\n".join(
                " / ".join(c["phrases"]) + " → " + c.get("skill", c["intent"])
                for c in commands
            )
        )
    if "process" in spec:
        dump(files / "process.json", spec["process"])
        shutil.copyfile(Path(__file__).with_name("next.py"), files / "next.py")
        (files / "checklist.md").write_text(
            "План v1\n\n"
            + "\n".join("- [ ] " + s["label"] for s in spec["process"]["stages"])
            + "\n\n## Для агента\n"
        )
        intro.append(
            "При старте и продолжении открой /home/node/.agents/mode/rules.md. Для задач с этапами используй /home/node/.agents/mode/checklist.md и передай описание в python3 /home/node/.agents/mode/next.py."
        )
    if info:
        intro.append(
            "В /home/node/.agents/mode доступны "
            + ", ".join(info)
            + ". Перед записью сверь соответствующие правила и актуальное состояние."
        )
    steps = stages(spec)
    if steps:
        dump(files / "workflows.json", spec.get("workflows", {}))
        for key, stage in steps.items():
            (files / (key + ".md")).write_text(guide(stage) + "\n")
        intro.append(
            "При постановке открой /home/node/.agents/mode/workflows.json и файл <этап>.md в той же папке. Разверни чек-лист конкретного этапа в Kaneo."
        )
    for cmd in member["skills"]:
        item = spec["skills"][cmd]
        body = [
            "---",
            "name: " + cmd,
            "description: " + json.dumps(item["description"], ensure_ascii=False),
            "---",
            "",
            item["description"],
            item.get("instructions", ""),
        ]
        if "stage" in item:
            body.append(guide(steps[item["stage"]]))
        if info:
            body.append(
                "Сверь правила в /home/node/.agents/mode. Перед передачей проверь результаты и зависимости."
            )
        out = skills / cmd / "SKILL.md"
        out.parent.mkdir()
        out.write_text("\n".join(body) + "\n")
    (dest / "instructions.md").write_text("\n\n".join(intro) + "\n")
    for p in dest.rglob("*"):
        if not p.is_symlink():
            p.chmod(0o755 if p.is_dir() else 0o644)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        publish()
    else:
        profile(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
