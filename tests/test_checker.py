import json
import subprocess
import sys
import unittest
from pathlib import Path

from grounded_or_not.checker import check, split_claims

ROOT = Path(__file__).resolve().parent.parent
POLICY = (ROOT / "examples" / "policy.txt").read_text(encoding="utf-8")


def answer(name: str) -> str:
    return (ROOT / "examples" / "answers" / name).read_text(encoding="utf-8")


class CheckerTests(unittest.TestCase):
    def test_split_claims_uses_sentences(self):
        claims = split_claims("Refunds take 5-7 days. Shipping is extra.")
        self.assertEqual(claims, ["Refunds take 5-7 days.", "Shipping is extra."])

    def test_supported_answer_is_grounded(self):
        report = check(POLICY, answer("supported.txt"))
        self.assertGreaterEqual(len(report.claims), 3)
        self.assertTrue(all(claim.verdict == "supported" for claim in report.claims))

    def test_unsupported_answer_is_not_grounded(self):
        report = check(POLICY, answer("unsupported.txt"))
        verdicts = {claim.verdict for claim in report.claims}
        self.assertTrue(verdicts & {"unsupported", "contradicted"})
        self.assertFalse(all(claim.verdict == "supported" for claim in report.claims))

    def test_mixed_answer_has_both_sides(self):
        report = check(POLICY, answer("mixed.txt"))
        verdicts = [claim.verdict for claim in report.claims]
        self.assertIn("supported", verdicts)
        self.assertTrue(any(verdict in {"unsupported", "contradicted", "partial"} for verdict in verdicts))

    def test_contradiction_is_flagged(self):
        report = check(POLICY, answer("contradicts.txt"))
        self.assertTrue(any(claim.verdict == "contradicted" for claim in report.claims))

    def test_off_topic_answer_is_unsupported(self):
        report = check(POLICY, answer("offtopic.txt"))
        self.assertTrue(all(claim.verdict == "unsupported" for claim in report.claims))

    def test_omissions_are_reported(self):
        report = check(POLICY, "You can request a refund within 14 days of purchase.")
        joined = " ".join(report.omissions).lower()
        self.assertIn("digital products", joined)
        self.assertIn("shipping fees", joined)

    def test_empty_input_raises(self):
        with self.assertRaises(ValueError):
            check("", "An answer.")
        with self.assertRaises(ValueError):
            check(POLICY, "   ")

    def test_cli_json_demo(self):
        result = subprocess.run(
            [sys.executable, "-m", "grounded_or_not", "demo", "--json"],
            cwd=str(ROOT),
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout)
        self.assertEqual(len(payload), 5)
        self.assertEqual(payload[0]["case"], "supported")


if __name__ == "__main__":
    unittest.main()
