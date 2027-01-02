import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import observe
import story


class Decisions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "lead").mkdir()
        self.path = self.root / "lead/3.json"
        self.cfg = {"member": "L", "project": "A"}
        self.r = {
            "project": "A",
            "lead": "L",
            "story": "s",
            "story_number": 2,
            "task": "q",
            "number": 3,
            "children": {"q": 3, "d": 4},
            "owners": {"q": "L", "d": "D"},
            "operator": "delegated_simulation",
            "basis": "explicit",
            "tag": "spec",
            "version": 1,
            "plan": "approved scope",
        }
        observe.save(self.path, self.r)
        self.sha = observe.sha(observe.pack(self.r))
        self.snap = {"status": "stories-open", "children": {"q": "done", "d": "to-do"}}
        mock = patch.object(observe, "board", return_value=self.snap)
        self.board = mock.start()
        self.addCleanup(mock.stop)

    def state(self):
        return story.watch(self.root, self.cfg)["3"]["stage"]

    def decide(self, command="Подтверди задачу №3"):
        return story.decide(self.root, self.cfg, command, self.sha)

    def test_external_only(self):
        self.assertEqual(self.state(), "awaiting_lead")
        for cmd in (
            "Начни работу по задаче №3",
            "Продолжи задачу №3",
            "Подтверди задачу №3 ещё",
        ):
            with self.assertRaises(ValueError):
                self.decide(cmd)
        self.assertEqual(self.state(), "awaiting_lead")
        self.assertEqual(self.decide(), self.decide())
        self.assertEqual(self.state(), "queued")
        self.snap["children"]["d"] = "in-progress"
        self.assertEqual(self.state(), "working")
        self.snap["children"]["d"] = "done"
        self.assertEqual(self.state(), "review")

    def test_stale(self):
        self.decide()
        observe.save(self.path, dict(self.r, plan="expanded"))
        self.assertEqual(self.state(), "changed")
        with self.assertRaises(ValueError):
            self.decide()

    def test_extra_child(self):
        self.snap["children"]["x"] = "done"
        with self.assertRaises(ValueError):
            self.decide()

    def test_invalid_lead(self):
        self.cfg["member"] = "other"
        with self.assertRaises(ValueError):
            self.decide()

    def test_missing_permission(self):
        self.board.side_effect = PermissionError
        self.assertEqual(self.state(), "changed")
        with self.assertRaises(PermissionError):
            self.decide()

    def test_decision_cannot_resume_failure(self):
        self.decide()
        self.cfg["cases"] = [{"bindings": [{"id": "s"}, {"id": "q"}], "history": {}}]
        with patch.object(
            observe, "execution_state", return_value=("FAILED", "quality_acceptance")
        ):
            self.assertEqual(self.state(), "blocked")
        with patch.object(
            observe, "execution_state", return_value=("PAUSED", "wait_approve_plan")
        ):
            self.assertEqual(self.state(), "awaiting_dispatch")

    def test_completion_scoped_and_replayed(self):
        import events

        self.decide()
        token = "3-4-" + self.sha
        with self.assertRaises(ValueError):
            events.receive(self.root, self.cfg, "early", token)
        self.snap["children"]["d"] = "done"
        first = events.receive(self.root, self.cfg, "first", token)
        self.assertEqual(first["snapshot"]["stage"], "review")
        self.assertFalse(first["duplicate"])
        self.assertTrue(
            events.receive(self.root, self.cfg, "second", "3-3-" + self.sha)[
                "duplicate"
            ]
        )
        for bad in ["3-9-" + self.sha, "3-4-" + "0" * 64, "3-4-../"]:
            with self.assertRaises(ValueError):
                events.receive(self.root, self.cfg, "bad", bad)

    def test_last_completion_runs_one_review(self):
        import events

        self.r["artifacts"] = {"4": "Result of task 4"}
        observe.save(self.path, self.r)
        self.sha = observe.sha(observe.pack(self.r))
        self.decide()
        self.snap["children"]["d"] = "done"
        with (
            patch.object(
                observe, "infer", return_value={"finding": "Проверить контракт"}
            ) as infer,
            patch.object(
                observe, "skill", return_value={"proof": {"skill": "lead-review"}}
            ),
        ):
            result = events.receive(
                self.root, self.cfg | {"model": "codex"}, "test1", "3-4-" + self.sha
            )
            replay = events.receive(
                self.root, self.cfg | {"model": "codex"}, "test2", "3-3-" + self.sha
            )
            self.assertTrue(replay["duplicate"])
            self.assertIn("Проверить контракт", result["summary"])
            self.assertEqual(result["skill"]["skill"], "lead-review")
            self.assertEqual(infer.call_count, 1)

    def test_replace_plan_preserves_old_decision_and_rejects_stale_events(self):
        import events
        import revise

        decision = self.decide()
        # Use a private tree for the runner mount.
        self.root = self.root / "deputy"
        self.root.mkdir()
        (self.root.parent / "lead").rename(self.root / "lead")
        self.path = self.root / "lead/3.json"
        inbox = self.root.parent / "production" / "inbox"
        inbox.mkdir(parents=True)
        ticket = observe.sha(b"old")
        (inbox / (ticket + ".json")).write_bytes(b"old")
        cfg = self.cfg | {
            "cases": [
                {"bindings": [{"id": "s"}, {"id": "q"}], "history": {"ticket": ticket}}
            ]
        }
        proposal = {
            "plan": "Updated schema",
            "author": "owner",
            "source": "a" * 64,
            "operator": "lead",
            "basis": "new request",
        }
        change = lambda: revise.replace(self.root, cfg, 3, self.sha, proposal)
        new = change()
        self.assertEqual(new, change())
        self.assertEqual(story.load(self.path)["version"], 2)
        self.assertEqual(story.load(self.path.with_name("3-v1.snapshot")), self.r)
        self.assertEqual(story.load(self.path.with_name("3-v1.decision")), decision)
        self.assertTrue((inbox / (ticket + ".superseded")).exists())
        self.assertEqual(self.state(), "awaiting_lead")
        with self.assertRaises(ValueError):
            self.decide()
        with self.assertRaises(ValueError):
            events.receive(self.root, self.cfg, "early", "3-3-" + self.sha)
        self.sha = new
        self.assertEqual(self.decide()["version"], 2)
