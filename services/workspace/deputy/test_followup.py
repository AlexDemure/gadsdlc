import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import followup
import observe as obs


class Followup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "state").mkdir()
        self.summary = {"cases": {"EX-2": "design_reviewed"}}
        self.cards = {
            "story": {
                "number": 1,
                "status": "stories-open",
                "assigned": True,
                "labels": [],
            },
            "task": {
                "number": 2,
                "status": "in-progress",
                "assigned": True,
                "labels": [],
            },
        }
        self.case = {
            "key": "EX-2",
            "scope": {},
            "permission": "design_only",
            "bindings": [
                {"id": k, "expected": v.copy()} for k, v in self.cards.items()
            ],
            "history": {"flow": "history"},
            "source": {"flow": "review", "through": "last"},
        }
        self.config = {
            "project": "p",
            "member": "m",
            "action": "review",
            "cases": [self.case],
            "employee": "worker",
            "rounds": 2,
        }
        self.rule = {
            "project": "p",
            "member": "m",
            "login": "test",
            "role": "developer",
            "case": "EX-2",
            "marker": "pinned",
            "grant": obs.sha(obs.pack(self.case)),
            "revision": "initial",
            "task": "task",
            "story": "story",
            "source_revision": "a" * 64,
            "facts": "facts",
            "path": "/workspace/projects/P/tasks/EX-2",
            "source": self.case["source"],
        }
        obs.save(self.root / "grant.json", self.config)
        obs.save(self.root / "followup.json", self.rule)
        obs.save(
            self.root / "state/EX-2.json",
            {
                "grant": self.rule["grant"],
                "final": "design_reviewed",
                "last": {"revision": "initial"},
            },
        )
        for name, value in [
            ("board", self.cards),
            ("execution_state", None),
            ("receipt", {"revision": "a" * 64, "output": {}}),
            (
                "review",
                {
                    "decision": "accept",
                    "revision": "a" * 64,
                    "reason": "verified",
                    "skill": {"skill": "developer-backend"},
                },
            ),
            ("call", None),
            ("dispatch", None),
        ]:
            mock = patch.object(obs, name, return_value=value)
            self.addCleanup(mock.stop)
            setattr(self, name, mock.start())
        self.execution_state.side_effect = lambda cfg, binding: (
            ("PAUSED", "wait_approve_plan")
            if binding["flow"] == "history"
            else ("SUCCESS", "last")
        )
        self.board.side_effect = lambda cfg, args: (
            {"delivered": True} if "receipt" in args else self.cards
        )

    def tick(self):
        return followup.tick(self.root, self.config, self.summary, "execution")

    def test_no_client_and_no_duplication(self):
        self.assertEqual(self.tick(), "design_confirmed")
        self.assertEqual(self.tick(), "design_confirmed")
        self.assertNotIn("happier", str(self.call.call_args).lower())
        self.review.assert_called_once()
        self.call.assert_called_once()
        self.assertTrue(self.board.call_args.args[1]["post"])

    def test_transfer(self):
        self.cards["task"]["assigned"] = False
        with self.assertRaises(ValueError):
            self.tick()
        self.review.assert_not_called()
        self.call.assert_not_called()

    def test_transfer_during_review(self):
        def reassign(*a):
            self.cards["task"]["assigned"] = False
            return self.review.return_value

        self.review.side_effect = reassign
        with self.assertRaises(ValueError):
            self.tick()
        self.call.assert_not_called()

    def test_revocation(self):
        def revoke(*a):
            (self.root / "followup.json").unlink()
            return self.review.return_value

        self.review.side_effect = revoke
        with self.assertRaises(FileNotFoundError):
            self.tick()
        self.call.assert_not_called()

    def test_unconfirmed_comment(self):
        self.board.side_effect = lambda cfg, args: (
            {"delivered": False} if "receipt" in args else self.cards
        )
        self.assertEqual(self.tick(), "verify_comment")
        self.assertEqual(self.tick(), "verify_comment")
        self.assertEqual(
            [
                c.args[1]["post"]
                for c in self.board.call_args_list
                if "receipt" in c.args[1]
            ],
            [True, False],
        )

    def test_wrong_version(self):
        self.receipt.return_value["revision"] = "other"
        with self.assertRaises(ValueError):
            self.tick()
        self.call.assert_not_called()

    def test_return(self):
        self.review.return_value["decision"] = "return"
        self.assertEqual(self.tick(), "submitted")
        self.dispatch.assert_called_once()
        self.assertFalse(any("post" in c.args[1] for c in self.board.call_args_list))
