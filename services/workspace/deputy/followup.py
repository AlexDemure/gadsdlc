"""Client-independent review of a pinned executor receipt."""

import json
from pathlib import PurePosixPath

import observe as obs

# The file destination is an immutable record under this assigned task.
STORE = """
from pathlib import Path
import sys,os,json
os.umask(0o077)
data=sys.stdin.buffer.read()
root=Path("/workspace/projects")
task=root.resolve()/Path(sys.argv[1]).relative_to(root)
folder=task/'evidence'
if task.resolve()!=task or not task.is_dir() or folder.resolve()!=folder or not folder.is_dir():
    raise PermissionError("task")
path=folder/('deputy-'+sys.argv[2]+'.json')
if path.is_symlink():raise PermissionError("link")
if not path.exists():
    with path.open('xb') as f:f.write(data)
if path.read_bytes()!=data:raise ValueError("conflict")
"""


def authorize(root, config, rule, case):
    obs.require(
        json.loads((root / "grant.json").read_bytes()) == config
        and json.loads((root / "followup.json").read_bytes()) == rule
    )
    obs.require(config["action"] == "review" and case["permission"] == "design_only")
    obs.require(
        rule["grant"] == obs.sha(obs.pack(case))
        and rule["member"] == config["member"]
        and rule["project"] == config["project"]
    )
    task = PurePosixPath(rule["path"])
    obs.require(
        task.is_relative_to("/workspace/projects")
        and ".." not in task.parts
        and task.name == case["key"]
        and task.parent.name == "tasks"
    )
    links = case["bindings"]
    obs.require(
        links[-1]["expected"]["status"] == "in-progress"
        and links[-1]["id"] == rule["task"]
        and links[0]["id"] == rule["story"]
    )
    args = {k: rule[k] for k in ("path", "login", "role", "task", "story", "marker")}
    obs.require(obs.check(obs.board(config, args), case))
    obs.require(
        obs.execution_state(config, case["history"]) == ("PAUSED", "wait_approve_plan")
    )
    return args


def tick(root, config, summary, execution):
    rule = json.loads((root / "followup.json").read_bytes())
    case = next(c for c in config["cases"] if c["key"] == rule["case"])
    if summary["cases"].get(case["key"]) != "design_reviewed":
        return "suspended"
    directory = root / "state"
    approved = json.loads((directory / (case["key"] + ".json")).read_bytes())
    digest = obs.sha(obs.pack(rule))
    path = directory / ("followup-" + digest + ".json")
    state = (
        json.loads(path.read_bytes()) if path.exists() else {"runs": [], "reviews": []}
    )
    if "final" in state:
        return state["final"]
    if "pending" in state:
        return "verify_dispatch"
    authorize(root, config, rule, case)
    obs.require(
        approved["grant"] == rule["grant"]
        and approved["final"] == "design_reviewed"
        and approved["last"]["revision"] == rule["revision"]
    )
    binding = (state["runs"] or [rule["source"]])[-1]
    obs.require(
        binding["flow"] == case["source"]["flow"]
        and binding["through"] == case["source"]["through"]
    )
    phase, _ = obs.execution_state(config, binding)
    if phase != "SUCCESS":
        return "executor_" + phase
    draft = obs.receipt(config, binding)
    if not state["runs"]:
        obs.require(draft["revision"] == rule["source_revision"])
    key = draft["revision"][:24]
    scoped = {**case, "scope": {**case["scope"], "facts": rule["facts"]}}
    if len(state["reviews"]) == len(state["runs"]):
        answer = obs.review(config, scoped, draft, "verify")
        answer.update(execution=execution, binding=binding, output=draft["output"])
        answer["reason"] = (
            answer["reason"].replace(chr(183), ",").replace(chr(8212), "-")
        )
        state["reviews"].append(answer)
        obs.save(path, state)
    answer = state["reviews"][-1]
    obs.require(
        answer["revision"] == draft["revision"]
        and len(state["reviews"]) == len(state["runs"]) + 1
    )
    args = authorize(root, config, rule, case)
    obs.call(
        "docker",
        "exec",
        "-i",
        "-u",
        "node",
        config["employee"],
        "python3",
        "-c",
        STORE,
        rule["path"],
        key,
        body=obs.pack(answer),
    )
    if answer["decision"] == "return" and len(state["runs"]) < min(config["rounds"], 2):
        feedback = {k: answer[k] for k in ("reason", "revision", "decision", "skill")}
        obs.dispatch(config, scoped, draft, feedback, path, state)
        return "submitted"
    status = {
        "return": "Нужна доработка.",
        "accept": "Проект проверки принят.",
        "hold": "Нужно решение владельца.",
    }[answer["decision"]]
    note = f"ИИ-заместитель. {status} Рецензия касается только проекта проверки. Решения по изменению продукта, слиянию и поставке остаются открытыми.\n\nМатериалы и обоснование в {rule['path']}/evidence/deputy-{key}.json"
    post = not state.get("posting")
    state["posting"] = True
    obs.save(path, state)
    result = obs.board(config, {**args, "receipt": note, "post": post})
    if not result["delivered"]:
        return "verify_comment"
    del state["posting"]
    state["final"] = {
        "return": "needs_review",
        "accept": "design_confirmed",
        "hold": "hold",
    }[answer["decision"]]
    obs.save(path, state)
    return state["final"]
