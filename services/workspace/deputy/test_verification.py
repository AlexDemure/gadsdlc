import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import install_check
import observe as obs
import request
import verification as v


class Verification(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = {
            "project": "p",
            "member": "a",
            "model": "codex",
            "executor": "codex",
        }
        self.cards = {
            "s": {
                "number": 1,
                "assigned": True,
                "status": "stories-open",
                "labels": [],
            },
            "t": {"number": 2, "assigned": True, "status": "in-progress", "labels": []},
        }
        links = [{"id": k, "expected": t} for k, t in self.cards.items()]
        auth = {
            "decision": "accept",
            "binding": {"execution": "first"},
            "revision": obs.sha(b"test"),
            "parent": "result",
        }
        self.files = {"run.sh": b"echo synthetic"}
        self.permit = dict(
            **self.config,
            bindings=links,
            expires=time.time() + 300,
            approval=auth,
            plan="test",
            files={k: obs.sha(val) for k, val in self.files.items()},
        )
        self.config.update(
            action="review", cases=[{"history": auth["binding"], "bindings": links[:1]}]
        )
        self.install()
        for name, value in [
            ("board", self.cards),
            ("skill", {"proof": {"skill": "qa-check"}}),
            ("execution_state", ("PAUSED", "wait_approve_plan")),
            ("receipt", {"revision": "result"}),
            ("call", b'{"ok":true}'),
            ("infer", {"decision": "accept", "reason": "ok here"}),
        ]:
            mock = patch.object(obs, name, return_value=value)
            self.addCleanup(mock.stop)
            setattr(self, name, mock.start())

    def install(self):
        raw = obs.pack(self.permit)
        self.id = obs.sha(raw)
        self.folder = self.root / "assignments" / self.id
        (self.folder / "bundle").mkdir(parents=True)
        (self.folder / "permit.json").write_bytes(raw)
        for k, data in self.files.items():
            (self.folder / "bundle" / k).write_bytes(data)

    def run_step(self, i):
        return v.handle(self.root, self.config, "execution1", self.id, v.STEPS[i])

    def test_checklist_cannot_change_between_reviews(self):
        for i in range(4):
            self.run_step(i)
        self.skill.return_value = {"proof": {"skill": "developer-frontend"}}
        with self.assertRaises(ValueError):
            self.run_step(4)
        self.assertEqual(self.infer.call_count, 1)

    def test_sequence_and_cache(self):
        for i in range(len(v.STEPS)):
            r = self.run_step(i)
            self.assertEqual(self.run_step(i), r)
        self.assertEqual(r["decision"], "accept")
        self.assertEqual(self.call.call_count, 2)
        self.assertEqual(
            [x.args[2] for x in self.infer.call_args_list], ["factory", "deputy"]
        )
        self.assertNotIn("reason", r)

    def test_veto(self):
        self.infer.side_effect = [
            {"decision": d, "reason": "test return"} for d in ("return", "accept")
        ]
        for i in range(5):
            r = self.run_step(i)
        self.assertEqual(r["decision"], "return")

    def test_no_reuse(self):
        self.run_step(0)
        with self.assertRaises(ValueError):
            v.handle(self.root, self.config, "execution2", self.id, v.STEPS[1])
        self.call.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.run_step(1)
        with self.assertRaises(ValueError):
            self.run_step(1)
        self.call.assert_called_once()

    def test_changed(self):
        with self.assertRaises(ValueError):
            self.run_step(1)
        self.run_step(0)
        self.cards["t"]["assigned"] = False
        with self.assertRaises(ValueError):
            self.run_step(1)
        self.cards["t"]["assigned"] = True
        (self.folder / "bundle/run.sh").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.run_step(1)
        self.call.assert_not_called()

    def test_invalid_permit(self):
        for mutation in [{"expires": 0}, {"plan": "other"}, {"member": "other"}]:
            old = self.permit
            self.permit = {**old, **mutation}
            self.install()
            with self.assertRaises(ValueError):
                self.run_step(0)
            self.permit = old
        self.call.assert_not_called()

    def test_operator_install(self):
        target = self.root / "private"
        target.mkdir()
        (target / "grant.json").write_bytes(obs.pack(self.config))
        with self.assertRaises(ValueError):
            install_check.install(target, self.folder, "0" * 64)
        self.assertEqual(install_check.install(target, self.folder, self.id), self.id)
        self.assertEqual(
            v.package(target / "assignments" / self.id, self.permit),
            {"run.sh": "echo synthetic"},
        )
        with self.assertRaises(ValueError):
            install_check.install(target, self.folder, self.id)

    def test_request(self):
        record = {
            "id": "execution1",
            "namespace": request.NAMESPACE,
            "flowId": "verification",
            "inputs": {"assignment": self.id},
            "state": {"current": "RUNNING"},
            "taskRunList": [{"taskId": v.STEPS[0], "state": {"current": "RUNNING"}}],
        }
        config = self.root / "grant.json"
        config.write_bytes(obs.pack(self.config))
        with patch.object(obs, "api", return_value=record):
            self.assertTrue(request.handle(config, "execution1")["ok"])
            record["inputs"]["cmd"] = "foreign"
            with self.assertRaises(ValueError):
                request.handle(config, "execution1")
