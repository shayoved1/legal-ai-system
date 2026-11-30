#!/usr/bin/env python3
"""Content Quality Eval Harness — command-line entrypoint.

Subcommands:
    list-models       show the configured model registry
    list-scenarios    show scenarios (optionally filtered by category)
    run               run the eval matrix and write results
    report            aggregate a run into a leaderboard (Markdown + CSV)
    score             attach a human 1-5 score to one result
"""

from __future__ import annotations

import argparse
import os
import sys

try:
    from dotenv import load_dotenv
except ImportError:  # optional dependency
    load_dotenv = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import report, runner  # noqa: E402


def _load_env():
    if load_dotenv:
        load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def cmd_list_models(args):
    registry = runner.get_model_registry()
    default_judge = runner.get_default_judge_model()
    print(f"Default judge model: {default_judge}\n")
    print(f"{'id':<26} {'provider':<12} {'model':<28} api_key_env")
    print("-" * 84)
    for mid, cfg in registry.items():
        print(
            f"{mid:<26} {cfg.get('provider',''):<12} "
            f"{str(cfg.get('model','')):<28} {cfg.get('api_key_env')}"
        )


def cmd_list_scenarios(args):
    scenarios = runner.load_scenarios(args.category)
    if not scenarios:
        print("No scenarios found.")
        return
    print(f"{'id':<32} {'category':<16} title")
    print("-" * 80)
    for s in scenarios:
        print(f"{s['id']:<32} {s['category']:<16} {s['title']}")
    print(f"\nTotal: {len(scenarios)} scenarios")


def cmd_run(args):
    _load_env()
    categories = _split(args.category) if args.category else runner.CATEGORIES
    for cat in categories:
        if cat not in runner.CATEGORIES:
            print(f"Unknown category: {cat}", file=sys.stderr)
            return 2
    model_ids = _split(args.models)
    prompt_versions = _split(args.prompt_versions)
    judge_model = args.judge or runner.get_default_judge_model()

    print(
        f"Running: categories={categories} models={model_ids} "
        f"prompt_versions={prompt_versions} judge={judge_model}"
    )
    run_dir = runner.run_eval(
        categories=categories,
        model_ids=model_ids,
        prompt_versions=prompt_versions,
        judge_model_id=judge_model,
        run_slug=args.slug or "run",
    )
    run_id = os.path.basename(run_dir)
    print(f"\nRun complete. run_id = {run_id}")
    print(f"Results written to: {run_dir}")
    print(f"Next: python cli.py report --run-id {run_id}")
    return 0


def cmd_report(args):
    entries, run_dir = report.report_run(args.run_id)
    md = report.render_markdown(entries, title=f"Leaderboard — {args.run_id}")
    print(md)
    print(f"Wrote {os.path.join(run_dir, 'leaderboard.md')}")
    print(f"Wrote {os.path.join(run_dir, 'leaderboard.csv')}")
    return 0


def cmd_score(args):
    scored = runner.apply_human_score(
        run_id=args.run_id,
        scenario_id=args.scenario,
        model_id=args.model,
        prompt_version=args.prompt_version,
        human_score=args.human_score,
        note=args.note or "",
    )
    print(
        f"Updated {args.scenario} [{args.prompt_version}/{args.model}]: "
        f"human_score={scored['human_score']} -> final_score={scored['final_score']}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Content Quality Eval Harness")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-models", help="List configured models")

    p_ls = sub.add_parser("list-scenarios", help="List scenarios")
    p_ls.add_argument("--category", help="Filter by category", default=None)

    p_run = sub.add_parser("run", help="Run the eval matrix")
    p_run.add_argument("--category", help="Comma-separated categories (default: all)")
    p_run.add_argument("--models", required=True, help="Comma-separated model ids")
    p_run.add_argument(
        "--prompt-versions", required=True, dest="prompt_versions",
        help="Comma-separated prompt versions, e.g. v1,v2",
    )
    p_run.add_argument("--judge", help="Judge model id (default from models.yaml)")
    p_run.add_argument("--slug", help="Optional slug for the run folder name")

    p_report = sub.add_parser("report", help="Build a leaderboard for a run")
    p_report.add_argument("--run-id", required=True, dest="run_id")

    p_score = sub.add_parser("score", help="Attach a human score to a result")
    p_score.add_argument("--run-id", required=True, dest="run_id")
    p_score.add_argument("--scenario", required=True)
    p_score.add_argument("--model", required=True)
    p_score.add_argument("--prompt-version", required=True, dest="prompt_version")
    p_score.add_argument("--human-score", required=True, type=float, dest="human_score")
    p_score.add_argument("--note", default="")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "list-models": cmd_list_models,
        "list-scenarios": cmd_list_scenarios,
        "run": cmd_run,
        "report": cmd_report,
        "score": cmd_score,
    }
    return handlers[args.command](args) or 0


if __name__ == "__main__":
    raise SystemExit(main())
