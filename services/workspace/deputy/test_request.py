import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import request


class RequestTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.grant = Path(tmp.name) / "grant.json"
        self.grant.write_text('{"model":"codex"}')
        self.record = dict(
            namespace=request.NAMESPACE,
            id="execution1",
            flowId="monitor",
            taskRunList=[
                dict(taskId="inspect_assignment", state=dict(current="RUNNING"))
            ],
            state=dict(current="RUNNING"),
        )
        self.work = dict(active=[44], queue=[48], cases={"EX-1": "waiting_plan"})
        for name, result in [
            ("api", self.record),
            ("main", self.work),
            ("infer", dict(summary="Готово")),
        ]:
            mock = patch.object(request.observe, name, return_value=result)
            self.addCleanup(mock.stop)
            setattr(self, name, mock.start())

    def invoke(self, ex="execution1"):
        return request.handle(self.grant, ex)

    def test_change_only(self):
        self.assertTrue(self.invoke()["analyzed"])
        self.assertTrue(self.invoke()["analyzed"])
        self.record["id"] = "execution2"
        self.assertFalse(self.invoke("execution2")["analyzed"])
        self.work["active"] = [45]
        self.record["id"] = "execution3"
        self.assertTrue(self.invoke("execution3")["analyzed"])
        self.assertEqual(self.infer.call_count, 2)
        self.assertEqual(self.main.call_count, 3)
        self.assertNotIn("EX-1", self.infer.call_args.args[1])

    def test_briefing(self):
        self.record.update(flowId="briefing", inputs={"model": "Qwen"})
        self.assertEqual(self.invoke()["effort"], "high")
        self.assertEqual(self.infer.call_args.args[0]["model"], "opencode")
        self.main.assert_called_once_with(self.grant, readonly=True)

    def test_reject(self):
        for bad in [
            dict(namespace="foreign"),
            dict(state={"current": "FAILED"}),
            dict(inputs={"project": "different"}),
            dict(id="other"),
            dict(taskRunList=[]),
            dict(flowId="briefing", inputs={"model": "other"}),
            dict(flowId="history"),
        ]:
            self.api.return_value = {**self.record, **bad}
            with self.assertRaises((KeyError, ValueError)):
                self.invoke()
        self.main.assert_not_called()
        self.infer.assert_not_called()

    def test_fail_closed(self):
        self.work["cases"] = {"hidden": "error_API"}
        with self.assertRaises(ValueError):
            self.invoke()
        self.infer.assert_not_called()

    def test_delayed_read_status(self):
        self.api.side_effect = [{**self.record, "taskRunList": []}, self.record]
        with patch("request.time.sleep"):
            self.assertTrue(self.invoke()["ok"])
        self.assertEqual(self.api.call_count, 2)
        self.main.assert_called_once()
        self.infer.assert_called_once()

    def test_no_decision_from_briefing(self):
        self.record.update(flowId="briefing", inputs={"model": "GPT"})
        self.work["cases"] = {"example": "design_reviewed"}
        r = self.invoke()
        self.assertEqual((r["waiting"], r["attention"]), (0, 0))
        self.main.assert_called_once_with(self.grant, readonly=True)
