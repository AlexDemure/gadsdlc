import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import observe as obs
import observer


class Observer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        obs.save(
            self.root / "observer.json",
            {"project": "p", "network": "agents", "employees": {"tester": "dev"}},
        )
        self.cfg = {
            "project": "p",
            "employee": "supervisor",
            "cases": [
                {
                    "bindings": [{"id": "s", "expected": {"number": 4}}],
                    "history": {"flow": "history", "execution": "abc"},
                }
            ],
        }
        self.data = {
            "card": {"status": "in-progress", "assigned": True, "labels": ["Сервер"]},
            "skill": "developer-backend",
            "story": 4,
            "stories": [{"id": "s", "number": 4}],
        }
        for name, value in [
            ("call", json.dumps({"x": {"Name": "dev", "IPv4Address": "192.0.2.1/24"}})),
            ("board", self.data),
            ("execution_state", ("FAILED", "quality_acceptance")),
            ("infer", {"summary": "Сверить состав"}),
        ]:
            p = patch.object(obs, name, return_value=value)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)

    def invoke(self, cmd):
        return observer.handle(self.root, self.cfg, "observer 192.0.2.1 " + cmd)

    def test_read_only(self):
        with patch.object(obs, "dispatch") as send, patch.object(obs, "api") as api:
            r = self.invoke("status 7")
            self.assertEqual(r, self.invoke("status 7"))
            self.assertEqual(r["route"], "read")
            self.assertEqual(r["runs"][0]["story"], 4)
            self.assertEqual(self.board.call_args.args[0]["employee"], "dev")
            self.assertEqual(self.board.call_args.args[0]["member"], "tester")
            self.infer.assert_not_called()
            send.assert_not_called()
            api.assert_not_called()
        self.assertIn("приёмка", observer.describe(observer.registered(self.cfg)))

    def test_no_external_action(self):
        for cmd in [
            "merge 7",
            "confirm 0",
            "history 7",
            "resume 0",
            "resume 7 yes",
            "deploy 1",
            "status -1",
        ]:
            with self.assertRaises(ValueError):
                self.invoke(cmd)
        self.board.assert_not_called()

    def test_identity(self):
        with self.assertRaises(ValueError):
            observer.handle(self.root, self.cfg, "observer 192.0.2.2 status 7")
        self.board.assert_not_called()
        self.board.return_value = {"error": "connect_kaneo"}
        self.assertEqual(self.invoke("resume 7"), {"error": "connect_kaneo"})
        self.execution_state.assert_not_called()

    def test_route(self):
        for status, expected in [
            ("done", "show_result"),
            ("in-progress", "check_resume"),
            ("to-do", "check_start"),
        ]:
            self.data["card"]["status"] = status
            self.assertEqual(self.invoke("resume 7")["route"], expected)
        self.data["card"]["assigned"] = False
        self.assertEqual(self.invoke("resume 7")["route"], "assignment_required")
        wrong = self.invoke("confirm 7")
        self.assertEqual(wrong["route"], "wrong_target")
        self.assertNotIn("skill", wrong)
        self.data["card"]["labels"] = ["Постановка"]
        del self.data["skill"]
        self.assertEqual(self.invoke("confirm 7")["route"], "role_required")
        self.data["skill"] = "lead-approve-requirements"
        with patch("story.decide") as approve:
            self.assertEqual(self.invoke("confirm 7")["route"], "check_approval")
            approve.assert_not_called()

    def test_advice_is_not_a_command(self):
        r = self.invoke("diagnose 7")
        self.assertEqual((r["effort"], r["route"]), ("high", "read"))
        self.assertNotIn("abc", self.infer.call_args.args[1])
        self.assertEqual(self.invoke("change 7")["route"], "assess_change")

    def test_unknown_or_ambiguous_binding(self):
        with patch.dict(self.cfg, {"cases": []}):
            self.assertEqual(
                self.invoke("status 7")["runs"][0]["phase"], "UNREGISTERED"
            )
        self.cfg["cases"] *= 2
        with self.assertRaises(ValueError):
            self.invoke("status 7")
        self.execution_state.assert_not_called()

    def test_revised_plan_blocks_resume_but_allows_questions(self):
        self.data["storyId"] = "s"
        self.data["card"]["number"] = 7
        (self.root / "lead").mkdir()
        proposal = {
            "story": "s",
            "project": "p",
            "version": 2,
            "number": 5,
            "parent_revision": "old",
        }
        obs.save(self.root / "lead/5.json", proposal)
        self.assertEqual(self.invoke("resume 7")["route"], "awaiting_revision")
        self.assertEqual(self.invoke("status 7")["route"], "read")
        obs.save(
            self.root / "lead/5-v2.decision", {"revision": obs.sha(obs.pack(proposal))}
        )
        self.assertEqual(self.invoke("resume 7")["route"], "check_resume")
