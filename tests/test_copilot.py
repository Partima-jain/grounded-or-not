import json
import unittest
from pathlib import Path

from copilot.pipeline import Copilot
from copilot.retrieve import split_passages

ROOT = Path(__file__).resolve().parent.parent


class CopilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.copilot = Copilot()

    def test_sample_doc_splits_into_sections(self):
        passages = split_passages(self.copilot.document)
        self.assertGreaterEqual(len(passages), 10)
        self.assertEqual(passages[0].id, "refund-window")

    def test_refund_question_is_cited_and_supported(self):
        result = self.copilot.ask("How many days do I have to request a refund?")
        self.assertFalse(result["refused"])
        self.assertIn("[1]", result["answer"])
        self.assertEqual(result["answer_mode"], "grounded-generate")
        self.assertEqual([step["stage"] for step in result["pipeline"]], ["retrieve", "generate", "cite", "check"])
        self.assertEqual(result["citations"][0]["id"], "refund-window")
        self.assertEqual(result["groundedness"]["summary"]["unsupported"], 0)
        self.assertEqual(result["groundedness"]["summary"]["contradicted"], 0)

    def test_yes_no_generation_and_follow_up(self):
        digital = self.copilot.ask("Can I get a refund after I download a digital product?")
        self.assertTrue(digital["answer"].lower().startswith("no,"))
        history = [
            {"role": "user", "content": "When is customer support open?"},
            {"role": "assistant", "content": "Support hours."},
        ]
        follow = self.copilot.ask("What about weekends?", history=history)
        self.assertFalse(follow["refused"])
        self.assertEqual(follow["citations"][0]["id"], "support-hours")
        self.assertIn("weekend", follow["answer"].lower())

    def test_out_of_scope_question_is_refused(self):
        result = self.copilot.ask("Do you offer a student discount?")
        self.assertTrue(result["refused"])
        self.assertEqual(result["citations"], [])

    def test_eval_set_has_twenty_questions(self):
        questions = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
        self.assertEqual(len(questions), 20)
        self.assertEqual(sum(1 for item in questions if item["should_refuse"]), 4)


if __name__ == "__main__":
    unittest.main()
