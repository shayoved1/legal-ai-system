"""Aggregate run results into a leaderboard (CSV + Markdown).

Reads one or more run folders' ``summary.csv`` and ranks combinations by mean
``final_score``, broken down by category, prompt_version, and model. This is the
harness's "results-based decision" output.
"""

from __future__ import annotations

import csv
import os
import statistics

from . import runner


def _read_summary(run_dir: str) -> list[dict]:
    path = os.path.join(run_dir, "summary.csv")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"No summary.csv in {run_dir}")
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_leaderboard(run_dirs: list[str]) -> list[dict]:
    """Return leaderboard entries grouped by (category, prompt_version, model)."""
    groups: dict[tuple, list[float]] = {}
    hard_fails: dict[tuple, int] = {}
    counts: dict[tuple, int] = {}
    for run_dir in run_dirs:
        for row in _read_summary(run_dir):
            if row.get("status") != "ok":
                continue
            key = (row["category"], row["prompt_version"], row["model_id"])
            score = _to_float(row.get("final_score"))
            if score is None:
                continue
            groups.setdefault(key, []).append(score)
            counts[key] = counts.get(key, 0) + 1
            if str(row.get("hard_fail")).lower() == "true":
                hard_fails[key] = hard_fails.get(key, 0) + 1

    entries = []
    for key, scores in groups.items():
        category, version, model = key
        entries.append(
            {
                "category": category,
                "prompt_version": version,
                "model_id": model,
                "n": counts[key],
                "mean_final_score": round(statistics.mean(scores), 1),
                "min_final_score": round(min(scores), 1),
                "max_final_score": round(max(scores), 1),
                "hard_fails": hard_fails.get(key, 0),
            }
        )
    entries.sort(key=lambda e: (-e["mean_final_score"], e["category"], e["prompt_version"]))
    return entries


def render_markdown(entries: list[dict], title: str = "Leaderboard") -> str:
    lines = [f"# {title}", ""]
    lines.append(
        "| Rank | Category | Prompt | Model | N | Mean | Min | Max | Hard-fails |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for i, e in enumerate(entries, start=1):
        lines.append(
            f"| {i} | {e['category']} | {e['prompt_version']} | {e['model_id']} | "
            f"{e['n']} | {e['mean_final_score']} | {e['min_final_score']} | "
            f"{e['max_final_score']} | {e['hard_fails']} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_leaderboard(entries: list[dict], out_dir: str) -> tuple[str, str]:
    md_path = os.path.join(out_dir, "leaderboard.md")
    csv_path = os.path.join(out_dir, "leaderboard.csv")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(render_markdown(entries))
    fields = [
        "category",
        "prompt_version",
        "model_id",
        "n",
        "mean_final_score",
        "min_final_score",
        "max_final_score",
        "hard_fails",
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for e in entries:
            writer.writerow(e)
    return md_path, csv_path


def report_run(run_id: str, results_dir: str | None = None) -> tuple[list[dict], str]:
    results_root = results_dir or runner.RESULTS_DIR
    run_dir = os.path.join(results_root, run_id)
    entries = build_leaderboard([run_dir])
    write_leaderboard(entries, run_dir)
    return entries, run_dir
