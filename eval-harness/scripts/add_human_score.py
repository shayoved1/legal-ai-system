#!/usr/bin/env python3
"""Attach a human 1-5 score + note to a specific result and recompute it.

Example:
    python scripts/add_human_score.py --run-id example_run \\
        --scenario lc_01_pirikh_shituf --model mock --prompt-version v1 \\
        --human-score 4 --note "טיוטה סבירה, חסר עומק אתי"
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import runner  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="Attach a human score to a result")
    parser.add_argument("--run-id", required=True, dest="run_id")
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--prompt-version", required=True, dest="prompt_version")
    parser.add_argument("--human-score", required=True, type=float, dest="human_score")
    parser.add_argument("--note", default="")
    args = parser.parse_args(argv)

    scored = runner.apply_human_score(
        run_id=args.run_id,
        scenario_id=args.scenario,
        model_id=args.model,
        prompt_version=args.prompt_version,
        human_score=args.human_score,
        note=args.note,
    )
    print(
        f"Updated {args.scenario} [{args.prompt_version}/{args.model}]: "
        f"human_score={scored['human_score']} -> final_score={scored['final_score']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
