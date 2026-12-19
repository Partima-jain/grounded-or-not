"""Run the 20-question eval locally and print metrics."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from copilot.pipeline import Copilot  # noqa: E402

QUESTIONS = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))


def claim_counts(report: dict) -> dict:
    summary = (report or {}).get("summary") or {}
    total = int(summary.get("total") or 0)
    bad = int(summary.get("unsupported") or 0) + int(summary.get("contradicted") or 0)
    return {"total": total, "bad": bad}


def main() -> int:
    copilot = Copilot()
    rows = []
    retrieval_hits = 0
    retrieval_total = 0
    refusal_correct = 0
    answered = 0
    unsupported_claims = 0
    total_claims = 0
    latencies = []

    for item in QUESTIONS:
        result = copilot.ask(item["question"])
        latencies.append(result["latency_ms"])
        top_ids = [passage["id"] for passage in result["passages"]]
        hit = False
        if item["should_refuse"]:
            refusal_correct += int(bool(result["refused"]))
        else:
            retrieval_total += 1
            hit = item["gold_passage"] in top_ids
            retrieval_hits += int(hit)
            refusal_correct += int(not result["refused"])
            if not result["refused"]:
                answered += 1
                counts = claim_counts(result.get("groundedness") or {})
                unsupported_claims += counts["bad"]
                total_claims += counts["total"]
        rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "refused": result["refused"],
                "hit": hit if not item["should_refuse"] else None,
                "mode": result["answer_mode"],
                "latency_ms": result["latency_ms"],
                "answer": result["answer"],
            }
        )

    metrics = {
        "questions": len(QUESTIONS),
        "retrieval_hit_rate": round(retrieval_hits / float(retrieval_total or 1), 3),
        "retrieval_hits": retrieval_hits,
        "retrieval_total": retrieval_total,
        "decision_accuracy": round(refusal_correct / float(len(QUESTIONS)), 3),
        "unsupported_claim_rate": round(unsupported_claims / float(total_claims or 1), 3),
        "unsupported_claims": unsupported_claims,
        "total_claims": total_claims,
        "answered": answered,
        "p50_latency_ms": int(statistics.median(latencies) if latencies else 0),
        "answer_mode": "grounded-generate",
    }
    output = {"metrics": metrics, "rows": rows}
    out_path = ROOT / "eval" / "results.json"
    out_path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    misses = [row for row in rows if row["hit"] is False or (row["refused"] and row["hit"] is not None) or ((not row["refused"]) and row["hit"] is None)]
    if misses:
        print("\nMisses:")
        for row in misses:
            print("- {0}: refused={1} hit={2} :: {3}".format(row["id"], row["refused"], row["hit"], row["question"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
