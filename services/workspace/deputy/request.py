"""One local request from the authenticated execution adapter. No shell inputs."""

import fcntl
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path

import archive
import events
import followup
import observe
import story
import verification

MODELS = {"GPT": "codex", "Qwen": "opencode"}
NAMESPACE = "factory.deputy"
PROMPT = """Ты наблюдатель истории. Получены только числа и статусы.
Составь короткую сводку по-русски без двоеточий. waiting означает ожидание согласования плана, returned означает отправку на доработку, attention означает необходимость проверки. Назови приоритет следующей проверки.
Не утверждай решения, не придумывай сроки и выполненные действия.
Не вызывай инструменты. Не пиши имена и адреса. Верни только JSON
{"summary":"до 400 символов"}. Не используй U+00B7 или U+2014."""


def resolve(config, execution):
    observe.require(re.fullmatch(r"[a-zA-Z0-9_-]{8,64}", execution))
    # Kestra can dispatch the HTTP call before its running state reaches the read API.
    for delay in (0, 0.25, 0.5, 1, 2):
        time.sleep(delay)
        run = observe.api(config, execution=execution)
        observe.require(run["id"] == execution and run["namespace"] == NAMESPACE)
        observe.require(run["state"]["current"] in ("CREATED", "QUEUED", "RUNNING"))
        if run["flowId"] in ("verification", "archive"):
            rehearsal = run["flowId"] == "archive"
            active = [
                s["taskId"]
                for s in run.get("taskRunList", [])
                if s["state"]["current"] == "RUNNING"
            ]
            if run["state"]["current"] == "RUNNING" and len(active) == 1:
                inputs = run.get("inputs") or {}
                observe.require(
                    set(inputs) == {"assignment"}
                    and active[0]
                    in (archive.STEPS if rehearsal else verification.STEPS)
                )
                return ("archive" if rehearsal else None), (
                    inputs["assignment"],
                    active[0],
                )
            continue
        if run["state"]["current"] == "RUNNING" and any(
            s["taskId"] == "inspect_assignment" and s["state"]["current"] == "RUNNING"
            for s in run.get("taskRunList", [])
        ):
            break
    else:
        raise ValueError("execution state unavailable")
    inputs = run.get("inputs") or {}
    if run["flowId"] == "monitor":
        if set(inputs) == {"event"} and inputs["event"]:
            return "event", inputs["event"]
        observe.require(
            inputs in ({}, {"event": None}, {"event": ""})
            and config["model"] in MODELS.values()
        )
        return False, config["model"]
    observe.require(run["flowId"] == "briefing" and set(inputs) == {"model"})
    return True, MODELS[inputs["model"]]


def totals(data):
    observe.require(data and "unavailable" not in data)
    states = list(data["cases"].values())
    observe.require(not any(s.startswith("error_") for s in states))
    return dict(
        active=len(data["active"]),
        queue=len(data["queue"]),
        waiting=sum(
            s in ("requirements_closed_waiting_plan", "waiting_plan") for s in states
        ),
        returned=states.count("submitted"),
        attention=sum(
            s
            not in (
                "waiting_plan",
                "requirements_closed_waiting_plan",
                "requirements_accepted",
                "design_reviewed",
                "submitted",
                "executor_RUNNING",
                "executor_CREATED",
            )
            for s in states
        ),
    )


def handle(grant, execution):
    config = json.loads(grant.read_bytes())
    readonly, harness = resolve(config, execution)
    if readonly == "event":
        return events.receive(grant.parent, config, execution, harness)
    if readonly == "archive":
        return archive.handle(grant.parent, config, execution, *harness)
    if readonly is None:
        return verification.handle(grant.parent, config, execution, *harness)
    folder = grant.parent / "state"
    folder.mkdir(exist_ok=True)
    with (folder / "request.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cache = folder / ("briefing.json" if readonly else "monitor.json")
        prev = json.loads(cache.read_bytes()) if cache.exists() else {}
        if prev.get("execution") == execution:
            return prev
        state = observe.main(grant, readonly=readonly)
        facts = totals(state)
        if not readonly and (grant.parent / "followup.json").is_file():
            state["followup"] = followup.tick(grant.parent, config, state, execution)
            if state["followup"] not in (
                "design_confirmed",
                "submitted",
                "executor_RUNNING",
                "executor_CREATED",
            ):
                facts["attention"] += 1
        plans = story.watch(grant.parent, config)
        if plans:
            state["plans"] = plans
            facts["attention"] += sum(p["stage"] == "changed" for p in plans.values())
        mark = observe.sha(observe.pack({k: v for k, v in state.items() if k != "at"}))
        changed = mark != prev.get("version")
        text = "Состояние не изменилось. Повторный анализ не требуется."
        if readonly or changed:
            response = observe.infer(
                {**config, "model": harness},
                PROMPT + "\n" + observe.pack(facts).decode(),
            )
            text = response["summary"]
            observe.require(isinstance(text, str) and 5 <= len(text.strip()) <= 850)
            text = " ".join(text.split()).replace(chr(183), ",").replace(chr(8212), "-")
        if plans:
            names = {
                "changed": "требуется сверка",
                "awaiting_lead": "ждёт техлида",
                "requirements": "постановка подтверждена",
                "queued": "в очереди",
                "working": "в работе",
                "blocked": "процесс остановлен",
                "awaiting_dispatch": "решение получено, ожидается передача в процесс",
                "review": "нужна общая проверка",
            }
            text = (
                " ".join(
                    (
                        "История №"
                        + str(plan.get("story", "?"))
                        + ", постановка №"
                        + key
                        + ", "
                        + names[plan["stage"]]
                        + (
                            " на приёмке"
                            if plan.get("step") == "quality_acceptance"
                            and plan["stage"] == "blocked"
                            else ""
                        )
                        + "."
                    )
                    for key, plan in list(plans.items())[:12]
                )
                + " "
                + text
            )
        if readonly and config.get("cases"):
            import observer

            text = observer.describe(observer.registered(config)) + "\n" + text
        result = dict(
            plans=plans,
            ok=True,
            execution=execution,
            version=mark,
            followup=state.get("followup", "off"),
            **facts,
            model=next(k for k, v in MODELS.items() if v == harness),
            effort="high",
            analyzed=readonly or changed,
            summary=text,
        )
        observe.save(cache, result)
        return result


if __name__ == "__main__":
    os.umask(0o077)
    try:
        grant = Path("grant.json").resolve()
        line = sys.stdin.readline(66).strip()
        if line.startswith("observer "):
            import observer

            answer = {
                "ok": True,
                "observer": observer.handle(
                    grant.parent, json.loads(grant.read_bytes()), line
                ),
            }
        else:
            answer = handle(grant, line)
    except Exception as exc:
        print(
            type(exc).__name__,
            [(f.name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)],
            file=sys.stderr,
        )
        answer = {"ok": False}
    print(json.dumps(answer, ensure_ascii=False))
