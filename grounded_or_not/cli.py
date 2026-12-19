from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .checker import Report, check

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"

DEMO_CASES = [
    ("supported", "policy.txt", "supported.txt"),
    ("not supported", "policy.txt", "unsupported.txt"),
    ("in between", "policy.txt", "mixed.txt"),
    ("contradicts", "policy.txt", "contradicts.txt"),
    ("off topic", "policy.txt", "offtopic.txt"),
]


def read_text(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8")


def format_report(report: Report) -> str:
    lines: List[str] = []
    summary = report.summary
    lines.append(
        "Summary: {supported} supported, {partial} partial, {unsupported} unsupported, {contradicted} contradicted ({total} claims)".format(
            **summary
        )
    )
    lines.append("")
    for index, claim in enumerate(report.claims, start=1):
        lines.append("{0}. [{1}] {2}".format(index, claim.verdict.upper(), claim.claim))
        lines.append("   reason: {0}".format(claim.reason))
        if claim.evidence:
            lines.append("   evidence: {0}".format(claim.evidence))
        if claim.missing_terms:
            lines.append("   unmatched terms: {0}".format(", ".join(claim.missing_terms)))
        lines.append("")
    if report.omissions:
        lines.append("Possible omissions (in the reference, missing from the answer):")
        for sentence in report.omissions:
            lines.append("- {0}".format(sentence))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def run_demo(as_json: bool) -> int:
    payload = []
    for label, reference_name, answer_name in DEMO_CASES:
        reference = (EXAMPLES / reference_name).read_text(encoding="utf-8")
        answer = (EXAMPLES / "answers" / answer_name).read_text(encoding="utf-8")
        report = check(reference, answer)
        if as_json:
            payload.append({"case": label, "report": report.to_dict()})
            continue
        print("=" * 72)
        print("Case: {0}".format(label))
        print("-" * 72)
        print("Answer:")
        print(answer.strip())
        print("-" * 72)
        print(format_report(report), end="")
    if as_json:
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check which parts of an AI answer are supported by a reference document."
    )
    parser.add_argument("reference", nargs="?", help="Path to the reference document, or 'demo'")
    parser.add_argument("answer", nargs="?", help="Path to the AI answer, or '-' for stdin")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    parser.add_argument(
        "--no-omissions",
        action="store_true",
        help="Skip listing reference facts the answer left out",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.reference == "demo" or (args.reference is None and args.answer is None):
        return run_demo(as_json=args.json)

    if not args.reference or not args.answer:
        parser.error("provide a reference path and an answer path, or run the demo")

    try:
        report = check(
            read_text(args.reference),
            read_text(args.answer),
            include_omissions=not args.no_omissions,
        )
    except (OSError, ValueError) as exc:
        print("error: {0}".format(exc), file=sys.stderr)
        return 1

    if args.json:
        json.dump(report.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(format_report(report))
    return 0
