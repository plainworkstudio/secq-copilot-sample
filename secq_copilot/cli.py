"""Command line interface for the offline Security Questionnaire Copilot."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, knowledge, workbook
from .answering import answer_question
from .model import INSUFFICIENT_EVIDENCE
from .retrieval import build_index


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="secq-copilot",
        description="Offline, deterministic security questionnaire copilot (no network, no APIs).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    answer = subparsers.add_parser("answer", help="Fill a questionnaire from a policy pack")
    answer.add_argument("--policy", required=True, help="Policy .md/.txt file or folder")
    answer.add_argument("--input", required=True, help="Input .xlsx or .csv questionnaire")
    answer.add_argument("--output", required=True, help="Output .xlsx or .csv path")
    answer.add_argument("--sheet", help="Only process this worksheet (.xlsx only)")
    answer.add_argument("--report", help="Optional JSON provenance report path")
    answer.add_argument(
        "--fail-on-insufficient",
        action="store_true",
        help="Exit with code 3 if any question lacks evidence",
    )

    probe = subparsers.add_parser(
        "probe", help="Answer a single question on stdout (no files modified)"
    )
    probe.add_argument("--policy", required=True, help="Policy .md/.txt file or folder")
    probe.add_argument("question", help="Question text in quotes")

    fixtures = subparsers.add_parser("fixtures", help="Generate synthetic demo fixtures")
    fixtures.add_argument("--out", default="fixtures", help="Destination directory")
    return parser


def _index_for(policy):
    return build_index(knowledge.load_knowledge(Path(policy)))


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "answer":
            index = _index_for(args.policy)
            destination, results = workbook.fill_questionnaire(
                args.input, index, args.output, args.sheet
            )
            insufficient = sum(1 for item in results if item.status == INSUFFICIENT_EVIDENCE)
            if args.report:
                report = Path(args.report)
                report.parent.mkdir(parents=True, exist_ok=True)
                report.write_text(workbook.report_json(results), encoding="utf-8")
            print(
                f"Wrote {destination} ({len(results)} questions, "
                f"{insufficient} insufficient evidence)"
            )
            if insufficient and args.fail_on_insufficient:
                return 3
            return 0
        if args.command == "probe":
            result = answer_question(args.question, _index_for(args.policy))
            print(f"Status: {result.status}")
            print(f"Answer: {result.answer}")
            print(f"Citation: {result.citation or '(none)'}")
            return 0
        if args.command == "fixtures":
            from .generate_fixtures import generate

            paths = generate(Path(args.out))
            print("Generated: " + ", ".join(str(path) for path in paths))
            return 0
    except (knowledge.KnowledgeError, workbook.QuestionnaireError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
