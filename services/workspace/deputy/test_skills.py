import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import board
import observe


class Skills(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "mode").mkdir()
        (self.root / "mode/process.json").write_text(
            json.dumps(
                {
                    "skills_by_label": {
                        "Сервер": "developer-backend",
                        "Веб": "developer-frontend",
                    }
                }
            )
        )
        self.person = {"skills": ["developer-backend"], "roles": ["developer"]}
        self.card = dict(
            number=7, status="in-progress", labels=["Сервер"], assigned=True
        )
        self.target = {"id": "T", "expected": self.card.copy()}
        self.task = dict(
            id="T", number=7, projectId="P", assigneeId="M", status="in-progress"
        )
        self.path = self.root / "skills/developer-backend/SKILL.md"
        self.path.parent.mkdir(parents=True)
        self.path.write_text(
            "---\nname: developer-backend\n---\nПроверь владельца данных."
        )

    def load(self):
        return board.read_skill(
            self.root, self.person, self.target, self.card, self.task, "P", "M"
        )

    def test_select_and_apply(self):
        ctx = self.load()
        self.assertEqual(
            ctx["proof"]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest()
        )
        with (
            patch.object(observe, "board", return_value=ctx),
            patch.object(
                observe,
                "infer",
                return_value={"decision": "hold", "reason": "Нет доказательства"},
            ) as infer,
        ):
            answer = observe.review(
                {"model": "codex", "instructions": {"initial": "Оцени"}},
                {"bindings": [self.target], "scope": {}},
                {"revision": "test"},
                "initial",
            )
        self.assertIn("Проверь владельца данных.", infer.call_args.args[1])
        self.assertEqual(answer["skill"], ctx["proof"])
        self.assertNotIn("instructions", answer)

    def test_reassignment_and_stale_labels(self):
        for key in ["projectId", "number", "status", "assigneeId", "id"]:
            with (
                self.subTest(key=key),
                patch.dict(self.task, {key: "other"}),
                self.assertRaises(PermissionError),
            ):
                self.load()
        with (
            patch.dict(self.card, {"labels": ["Веб"]}),
            self.assertRaises(PermissionError),
        ):
            self.load()

    def test_ambiguous_unassigned_or_absent(self):
        for labels in [[], ["Веб"], ["Сервер", "Веб"], ["Другое"]]:
            self.card["labels"] = self.target["expected"]["labels"] = labels
            with self.subTest(labels=labels), self.assertRaises(PermissionError):
                self.load()

    def test_no_role_or_corrupt_file(self):
        with (
            patch.dict(self.person, {"roles": ["qa"]}),
            self.assertRaises(PermissionError),
        ):
            self.load()
        self.path.write_text("---\nname: other\n---")
        with self.assertRaises(ValueError):
            self.load()
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.load()
