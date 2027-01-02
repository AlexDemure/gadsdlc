import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import observe as client


class Handoff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.assignment = {
            "number": 1,
            "assigned": True,
            "labels": ["A"],
            "status": "in-progress",
        }
        self.cards = {"task": self.assignment}
        self.handoff = {
            "execution": "execution1",
            "ticket": "f" * 64,
            "flow": "history",
            "through": "intake.approval",
        }
        self.case = {
            "key": "T-1",
            "bindings": [{"id": "task", "expected": copy.deepcopy(self.assignment)}],
            "history": self.handoff,
            "source": self.handoff,
            "scope": "example",
            "revision": "one",
            "permission": "requirements_only",
        }
        self.config = {
            "action": "review",
            "rounds": 1,
            "inbox": str(self.folder),
            "namespace": "test",
            "executor": "codex",
            "instructions": {"intake.task": "A", "revision.result": "B"},
        }

        def mock(name, **kwargs):
            ctx = patch.object(client, name, **kwargs)
            self.addCleanup(ctx.stop)
            return ctx.start()

        self.board = mock("board", return_value=self.cards)
        self.state = mock(
            "execution_state",
            side_effect=lambda c, b: (
                ("PAUSED", "wait_approve_plan")
                if b["flow"] == "history"
                else ("SUCCESS", "revision_result")
            ),
        )
        self.receipt = mock(
            "receipt",
            side_effect=lambda c, b: {
                "revision": "one" if b["flow"] == "history" else "two",
                "output": "draft",
            },
        )
        self.context = {"proof": {"skill": "developer-backend"}}
        self.skill = mock("skill", return_value=self.context)
        self.review = mock(
            "review",
            side_effect=lambda c, k, d, m: {
                "decision": "accept" if m == "verify" else "return",
                "reason": "evidence",
                "skill": self.context["proof"],
                "revision": d["revision"],
            },
        )
        self.api = mock(
            "api",
            side_effect=lambda c, ticket: {
                "flowId": "revision",
                "id": "execution2",
                "namespace": "test",
                "inputs": {"ticket": ticket},
            },
        )

    def tick(self):
        return client.act(self.config, self.case, self.cards, self.folder)

    def test_roundtrip(self):
        self.assertEqual(self.tick(), "submitted")
        self.assertEqual(self.tick(), "requirements_accepted")
        self.assertEqual(self.tick(), "requirements_accepted")
        self.assertEqual(self.api.call_count, 1)
        self.assertEqual(self.review.call_count, 2)
        self.assignment["status"] = "done"
        self.assertEqual(self.tick(), "requirements_closed_waiting_plan")
        state = json.loads((self.folder / "T-1.json").read_bytes())
        self.assertEqual(state["reviews"][-1]["revision"], "two")

    def test_ownership(self):
        self.assignment["assigned"] = False
        self.assertEqual(self.tick(), "assignment_changed")
        self.review.assert_not_called()

    def test_reassigned_during_review(self):
        self.board.return_value = {"task": dict(self.assignment, assigned=False)}
        self.assertEqual(self.tick(), "assignment_changed")
        self.api.assert_not_called()

    def test_no_dispatch_on_skill_change(self):
        self.skill.return_value = {"proof": {"skill": "developer-frontend"}}
        with self.assertRaises(ValueError):
            self.tick()
        self.api.assert_not_called()

    def test_unavailable_mcp(self):
        self.skill.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.tick()
        self.api.assert_not_called()

    def test_unknown_post(self):
        self.api.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.tick()
        self.assertEqual(self.tick(), "verify_dispatch")
        self.api.assert_called_once()

    def test_observe(self):
        self.config["action"] = "observe"
        self.assertEqual(self.tick(), "waiting_plan")
        self.review.assert_not_called()
        self.api.assert_not_called()

    def test_wrong_version(self):
        self.case["revision"] = "other"
        with self.assertRaises(ValueError):
            self.tick()
        self.api.assert_not_called()

    def test_wrong_binding(self):
        self.case["source"] = dict(self.handoff, execution="other")
        with self.assertRaises(ValueError):
            self.tick()
        self.review.assert_not_called()

    def test_review_budget(self):
        self.config["rounds"] = 0
        self.assertEqual(self.tick(), "needs_review")
        self.api.assert_not_called()

    def test_no_merge(self):
        self.state.side_effect = None
        self.state.return_value = ("PAUSED", "wait_allow_merge")
        self.assertEqual(self.tick(), "history_PAUSED")
        self.api.assert_not_called()

    def test_design_never_approves_a_plan(self):
        self.case["permission"] = "design_only"
        self.assertEqual(self.tick(), "submitted")
        self.assertEqual(self.tick(), "design_reviewed")
        self.config["action"] = "observe"
        self.assertEqual(self.tick(), "design_reviewed")
        self.assertEqual(self.api.call_count, 1)
        self.assertEqual(self.review.call_count, 2)
