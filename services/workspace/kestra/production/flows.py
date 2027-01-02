"""Generate Kestra graphs from the same compiled routes the clients consume."""

from pathlib import Path
import sys

import yaml


def graph(namespace, route, stages):
    tasks = []

    def step(name, pause=False):
        key = name.replace(".", "_")
        if pause:
            tasks.append(
                dict(id="wait_" + key, type="io.kestra.plugin.core.flow.Pause")
            )
        tasks.append(
            dict(
                id=key,
                type="io.kestra.plugin.core.http.Request",
                uri="http://development:8092/run/{{ inputs.ticket }}/"
                + route
                + "/"
                + name,
                method="POST",
                headers={"X-Execution": "{{ execution.id }}"},
                options={
                    "followRedirects": False,
                    "timeout": {"connectTimeout": "PT5S", "readIdleTimeout": "PT105S"},
                },
            )
        )

    for stage in stages:
        if stage == "delivery.deploy":
            step("allow_merge", True)
            step("merge", True)
            step("allow_deploy", True)
        step(stage)
        if stage == "intake.approval" or stage == "intake.task" and route == "task":
            step("approve_plan", True)
    if len(set(t["id"] for t in tasks)) != len(tasks):
        raise ValueError("Повтор идентификатора")
    return dict(
        id=route,
        namespace=namespace,
        inputs=[dict(id="ticket", type="STRING", validator="^[a-f0-9]{64}$")],
        tasks=tasks,
    )


def render(root, dest):
    dest.mkdir(parents=True, exist_ok=True)
    revision = graph(root.name, "revision", ["intake.task", "revision.result"])
    (dest / "revision.yaml").write_text(yaml.safe_dump(revision, sort_keys=False))
    for path in sorted((root / "routes").glob("*.yaml")):
        stages = yaml.safe_load(path.read_text())["stages"]
        for name in stages:
            if not (root / "stages" / (name + ".yaml")).is_file():
                raise ValueError(name)
        flow = graph(root.name, path.stem, stages)
        (dest / path.name).write_text(yaml.safe_dump(flow, sort_keys=False))


if __name__ == "__main__":
    render(Path(sys.argv[1]), Path(sys.argv[2]))
