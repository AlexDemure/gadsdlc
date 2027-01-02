import io
import json
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import archive
import observe as obs
import request


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = {
            "project": "p",
            "model": "codex",
            "member": "m",
            "executor": "codex",
        }
        self.grant = self.root / "grant.json"
        obs.save(self.grant, self.cfg)
        self.raw = io.BytesIO()
        with zipfile.ZipFile(self.raw, "w") as z:
            z.writestr("app/a.py", "a=1\n")
            z.writestr("app/../x.py", "b=1")
            z.writestr("app/.env", "ignored")
        data = {
            "check.py": b"pass",
            "study.zip": b"data",
            "source.zip": self.raw.getvalue(),
        }
        self.p = {
            **self.cfg,
            "series": "training",
            "image": "sha256:" + "a" * 64,
            "prefix": "",
            "targets": {"app/a.py": "A"},
            "expires": time.time() + 300,
            "plan": "Exercise",
            "qa": {},
            "developer": {},
            "developer_skill": "developer-backend",
            "digests": {k: obs.sha(v) for k, v in data.items()},
        }
        self.key = obs.sha(obs.pack(self.p))
        self.base = self.root / "archives" / self.key
        self.base.mkdir(parents=True)
        for k, v in data.items():
            (self.base / k).write_bytes(v)
        obs.save(self.base / "permit.json", self.p)
        self.current = self.base.parent / "training" / "current"
        self.current.parent.mkdir()
        self.current.write_text(self.key)

    def invoke(self, step, ex="execution1"):
        return archive.handle(self.root, self.cfg, ex, self.key, step)

    def test_scoped_files_and_patches(self):
        self.assertEqual(archive.source(self.raw.getvalue(), ""), {"app/a.py": "a=1\n"})

        def edit(a, b):
            return {"start": a, "end": b, "code": "a=2"}

        for edits in ([edit(0, 1)], [edit(1, 2)], [edit(1, 1)] * 2, []):
            with self.assertRaises(ValueError):
                archive.apply("a=1", edits)
        self.assertEqual(archive.apply("a=1", [edit(1, 1)]), "a=2\n")

    def test_single_execution_and_revocation(self):
        with patch.object(archive, "ask", return_value={"plan": "test"}) as ask:
            with self.assertRaises(ValueError):
                self.invoke("implement")
            self.assertEqual(self.invoke("intake"), self.invoke("intake"))
            self.assertEqual(ask.call_count, 1)
            with self.assertRaises(ValueError):
                self.invoke("intake", "execution2")
            self.current.write_text("b" * 64)
            with self.assertRaises(ValueError):
                self.invoke("baseline")

    def test_change_during_inference_and_modified_suite(self):
        def revoke(*args):
            self.current.write_text("c" * 64)
            return {"plan": "test"}

        with patch.object(archive, "ask", side_effect=revoke):
            with self.assertRaises(ValueError):
                self.invoke("intake")
        self.assertEqual(
            json.loads((self.base / "state.json").read_bytes())["steps"], {}
        )
        self.current.write_text(self.key)
        (self.base / "check.py").write_text("print(1)")
        with self.assertRaises(ValueError):
            self.invoke("intake")

    def test_route_validates_flow_and_running_step(self):
        task = {"taskId": "intake", "state": {"current": "RUNNING"}}
        run = {
            "id": "execution1",
            "namespace": request.NAMESPACE,
            "flowId": "archive",
            "taskRunList": [task],
            "state": {"current": "RUNNING"},
            "inputs": {"assignment": self.key},
        }
        with (
            patch.object(obs, "api", return_value=run),
            patch.object(archive, "ask", return_value={"plan": "test"}),
        ):
            self.assertEqual(request.handle(self.grant, run["id"])["step"], "intake")
            task["taskId"] = "approve_plan"
            with self.assertRaises(ValueError):
                request.handle(self.grant, run["id"])

    def test_return_is_not_a_release(self):
        results = {"passed": 1, "failed": [], "suite": "test"}
        review = {
            "decision": "return",
            "reason": "actual issue",
            "return_files": ["app/a.py"],
        }
        feedback = {"plan": "test"}
        answer = {"edits": [{"start": 1, "end": 1, "code": "a=2"}]}
        with (
            patch.object(archive, "test", return_value=results),
            patch.object(
                archive, "ask", side_effect=[feedback, review, answer, review]
            ),
            patch.object(
                obs,
                "skill",
                side_effect=[
                    {"proof": {"skill": k}}
                    for k in ("qa-check", "developer-backend", "qa-check")
                ],
            ),
        ):
            for step in archive.STEPS[:-1]:
                self.invoke(step)
            with self.assertRaises(ValueError):
                self.invoke("package")
            self.assertFalse((self.base / "candidate.zip").exists())
            state = json.loads((self.base / "state.json").read_bytes())
            self.assertEqual(state["steps"]["revise"]["files"]["app/a.py"], "a=2\n")

    def test_registration_requires_current_parent_and_one_submission(self):
        import rehearse

        folder = self.root / "incoming"
        folder.mkdir()
        for name in self.p["digests"]:
            (folder / name).write_bytes((self.base / name).read_bytes())
        plan = {
            k: self.p[k]
            for k in (
                "prefix",
                "plan",
                "series",
                "image",
                "targets",
                "digests",
                "expires",
            )
        }
        plan.update(count=1, developer=7, qa=9, parent=self.key)
        obs.save(folder / "plan.json", plan)
        cards = {str(i): {"number": i, "assigned": True} for i in [7, 9]}

        def skill(config, binding):
            return {
                "proof": {
                    "skill": "qa-check" if binding["id"] == "9" else "developer-backend"
                }
            }

        with (
            patch.object(obs, "board", return_value=cards),
            patch.object(obs, "skill", side_effect=skill),
        ):
            key = rehearse.register(self.root, self.cfg, folder)
            self.assertEqual(key, rehearse.register(self.root, self.cfg, folder))
            obs.save(folder / "plan.json", plan | {"plan": "stale update"})
            with self.assertRaises(ValueError):
                rehearse.register(self.root, self.cfg, folder)
        run = {
            "id": "job12345",
            "namespace": "factory.deputy",
            "flowId": "archive",
            "inputs": {"assignment": key},
        }
        with patch.object(obs, "call", return_value=obs.pack(run)) as send:
            config = self.cfg | {"netrc": "file", "api": "local"}
            for _ in range(2):
                self.assertEqual(rehearse.launch(self.root, config, key), run["id"])
            send.assert_called_once()
