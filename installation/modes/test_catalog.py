import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build
import yaml
from catalog import ROOT, catalog, factories, stages


class LayoutTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "factories"
        shutil.copytree(
            ROOT / "factories",
            self.root,
            ignore=shutil.ignore_patterns("sessions", "knowledge"),
        )
        self.project = next((self.root / "development").iterdir())
        self.name = self.project.name + "-development"
        self.workflow = self.project / "workflow"

    def test_routes_workers_and_personal_profiles(self):
        definitions = factories(self.root)
        out = self.base / "compiled"
        with patch.object(build, "factories", return_value=definitions):
            agents = build.build(out)
        self.assertIn(self.name, agents)
        for key, (users, _) in agents.items():
            factory = definitions[key]
            mode = factory.mode
            self.assertEqual(factory.manifest["name"], key)
            self.assertEqual(factory.manifest["schemaVersion"], "0.2.0")
            portable = out / key / "open-factory"
            self.assertEqual(
                yaml.safe_load((portable / "factory.yaml").read_text()),
                factory.manifest,
            )
            for role, kind in factory.workers.items():
                worker = portable / "workers" / role
                meta = (worker / "worker.md").read_text().split("---\n", 2)[1]
                self.assertEqual(yaml.safe_load(meta)["workerRole"], kind)
                self.assertEqual(
                    {p.parent.name for p in worker.glob("skills/*/SKILL.md")},
                    {
                        cmd
                        for cmd, item in mode["skills"].items()
                        if item["role"] == role
                    },
                )
            for user in users:
                dest = self.base / user / key
                build.profile(out / key / "configuration", dest, user)
                if mode.get("process"):
                    routes = yaml.safe_load((dest / "mode/process.json").read_text())[
                        "skills_by_label"
                    ]
                    assigned = mode["team"][user]["skills"]
                    self.assertLessEqual(set(routes.values()), set(assigned))
                    for label, skill in [
                        ("Сервер", "developer-backend"),
                        ("Веб", "developer-frontend"),
                    ]:
                        self.assertEqual(
                            routes.get(label), skill if skill in assigned else None
                        )
                self.assertEqual(
                    {p.parent.name for p in dest.glob("skills/*/SKILL.md")},
                    set(mode["team"][user]["skills"]),
                )
            if not mode.get("workflows"):
                self.assertFalse((out / key / "kestra").exists())
                continue
            root = out / key / "kestra" / factory.namespace
            for name, sequence in mode["workflows"].items():
                route = yaml.safe_load((root / "routes" / (name + ".yaml")).read_text())
                self.assertEqual(route, {"stages": sequence})
                for step in sequence:
                    self.assertEqual(
                        yaml.safe_load(
                            (root / "stages" / (step + ".yaml")).read_text()
                        ),
                        stages(mode)[step],
                    )

    def test_unknown_file_and_old_layout(self):
        for path in [
            self.root / "cowork.yaml",
            self.project / "unexpected.yaml",
            self.project / "unexpected.yml",
        ]:
            with self.subTest(path=path):
                path.write_text("{}")
                with self.assertRaises(ValueError):
                    catalog(self.root)
                path.unlink()

    def test_untrusted_or_invalid_input(self):
        p = self.root / "cowork/access/team.yaml"
        for value in [
            "member: 1\nmember: 2",
            "a: &a 1\nb: *a",
            "!!python/tuple []",
            "bad: {roles: [other], skills: []}",
        ]:
            with self.subTest(value=value):
                p.write_text(value)
                with self.assertRaises(ValueError):
                    catalog(self.root)

    def test_missing_stage_and_invalid_reference(self):
        p = self.workflow / "development/backend/todo.yaml"
        content = p.read_bytes()
        p.unlink()
        with self.assertRaisesRegex(ValueError, "todo.yaml"):
            catalog(self.root)
        p.write_bytes(content)
        (self.workflow / "routes.yaml").write_text("history: [absent.step]")
        with self.assertRaisesRegex(ValueError, "Этапы процесса"):
            catalog(self.root)

    def test_no_links_and_no_runtime_documents(self):
        (self.project / "knowledge").mkdir()
        (self.project / "knowledge/notes.yaml").write_text("untrusted")
        self.assertIn(self.name, catalog(self.root))
        (self.project / "other").symlink_to(self.project / "workflow")
        with self.assertRaisesRegex(ValueError, "Ссылка"):
            catalog(self.root)

    def test_reject_duplicate_foreman(self):
        p = self.project / "access/roles/developer/role.yaml"
        p.write_text(p.read_text().replace("implement", "foreman"))
        with self.assertRaisesRegex(ValueError, "foreman"):
            catalog(self.root)

    def test_invalid_assignment_preserves_existing_build(self):
        site = self.base / "site"
        site.mkdir()
        (site / "modes").mkdir()
        old = site / "modes/main.tf"
        old.write_text("unchanged")
        with (
            patch.object(build, "SITE", site),
            patch.object(build, "factories", side_effect=lambda: factories(self.root)),
        ):
            (self.root / "cowork/access/team.yaml").write_text(
                "unknown: {roles: [member], skills: []}"
            )
            with self.assertRaises(ValueError):
                build.publish()
        self.assertEqual(old.read_text(), "unchanged")
