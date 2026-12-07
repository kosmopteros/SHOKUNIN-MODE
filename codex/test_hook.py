# SPDX-License-Identifier: CC-BY-4.0
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import hook


class HookTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({"budget_command": [sys.executable], "reviewer_command": [sys.executable]}))
        self.transcript = self.root / "session.jsonl"
        self.common = {"session_id": "s", "turn_id": "t", "cwd": str(self.root), "transcript_path": str(self.transcript)}

    def enroll(self, mode):
        prompt = "!shokunin-master " + mode + "\nInspect this work."
        events = [
            {"type": "event_msg", "payload": {"type": "user_message", "message": "Keep my original constraint."}},
            {"type": "event_msg", "payload": {"type": "agent_message", "phase": "final_answer", "message": "Prior dialogue."}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": prompt}},
            {"type": "response_item", "payload": {"role": "developer", "content": "Hidden context."}},
        ]
        self.transcript.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
        return hook.handle(dict(self.common, hook_event_name="UserPromptSubmit", prompt=prompt), self.config)

    def stop(self, **kw):
        event = dict(self.common, hook_event_name="Stop", stop_hook_active=False, last_assistant_message="Actual answer or executor summary.")
        event.update(kw)
        return hook.handle(event, self.config)

    def test_not_enrolled(self):
        with patch.object(hook, "run_command") as run:
            self.assertEqual(self.stop(), {})
            run.assert_not_called()

    def test_work_and_one_continuation(self):
        self.enroll("work")
        with patch.object(hook, "run_command", side_effect=[{"allow": True}, {"decision": "continue", "observation": "実際の変更", "direction": "不足を直す"}, {"allow": True}]) as run:
            result = self.stop()
            self.assertEqual(result["decision"], "block")
            self.assertIn("not new user authorization", result["reason"])
            review = run.call_args_list[1].args[1]
            self.assertIn("Keep my original constraint.", review)
            self.assertNotIn("Actual answer or executor summary.", review)
            self.assertNotIn("Hidden context.", review)
            self.assertEqual(self.stop(), {})
            self.assertEqual(self.stop(stop_hook_active=True), {})
            self.assertEqual(run.call_count, 3)

    def test_dialogue_accept(self):
        self.enroll("dialogue")
        with patch.object(hook, "run_command", side_effect=[{"allow": True}, {"decision": "accept", "observation": "十分", "direction": ""}]) as run:
            self.assertEqual(self.stop(), {})
            review = run.call_args_list[1].args[1]
            self.assertIn("Prior dialogue.", review)
            self.assertIn("Actual answer or executor summary.", review)
            self.assertEqual(run.call_count, 2)

    def test_budget_denied(self):
        self.enroll("work")
        with patch.object(hook, "run_command", return_value={"allow": False}) as run:
            self.assertIn("unavailable", self.stop()["systemMessage"])
            self.assertEqual(run.call_count, 1)

    def test_missing_context(self):
        self.enroll("work")
        self.transcript.write_text("", encoding="utf-8")
        with patch.object(hook, "run_command") as run:
            self.assertIn("unavailable", self.stop()["systemMessage"])
            run.assert_not_called()

    def test_invalid_accept(self):
        self.enroll("work")
        with patch.object(hook, "run_command", side_effect=[{"allow": True}, {"decision": "accept", "observation": "", "direction": ""}]):
            self.assertIn("unavailable", self.stop()["systemMessage"])


if __name__ == "__main__":
    unittest.main()
