"""Run orchestration and shared config loading.

For each (scenario x prompt_version x model) the runner: builds the prompt,
generates an output, judges it, scores it, and writes a raw JSON record plus a
row in ``summary.csv``. Missing API keys are recorded as ``skipped_no_key`` and
judge parse failures as ``judge_parse_error`` instead of crashing the run.
"""

from __future__ import annotations

import csv
import datetime as _dt
import json
import os
import re

import yaml

from . import judge, providers, scoring

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONFIG_DIR = os.path.join(ROOT, "config")
SCENARIOS_DIR = os.path.join(ROOT, "scenarios")
PROMPTS_DIR = os.path.join(ROOT, "prompts")
RESULTS_DIR = os.path.join(ROOT, "results")

CATEGORIES = ["legal_content", "seo_content", "service_inquiry"]

CSV_FIELDS = [
    "scenario_id",
    "category",
    "prompt_version",
    "model_id",
    "status",
    "judge_mode",
    "overall_score",
    "final_score",
    "hard_fail",
    "human_score",
    "human_note",
    "must_avoid_violations",
    "overall_notes",
]


# --------------------------------------------------------------------------- #
# Config loading
# --------------------------------------------------------------------------- #

def load_models_config() -> dict:
    with open(os.path.join(CONFIG_DIR, "models.yaml"), encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def get_model_registry() -> dict:
    cfg = load_models_config()
    return {m["id"]: m for m in cfg["models"]}


def get_default_judge_model() -> str:
    return load_models_config().get("default_judge_model", "mock")


def load_rubrics() -> dict:
    with open(os.path.join(CONFIG_DIR, "rubrics.yaml"), encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_scenarios(category: str | None = None) -> list[dict]:
    scenarios = []
    cats = [category] if category else CATEGORIES
    for cat in cats:
        cat_dir = os.path.join(SCENARIOS_DIR, cat)
        if not os.path.isdir(cat_dir):
            continue
        for name in sorted(os.listdir(cat_dir)):
            if name.endswith(".json"):
                with open(os.path.join(cat_dir, name), encoding="utf-8") as fh:
                    scenarios.append(json.load(fh))
    return scenarios


def load_prompt(category: str, version: str) -> str:
    path = os.path.join(PROMPTS_DIR, category, f"{version}.md")
    with open(path, encoding="utf-8") as fh:
        return fh.read().strip()


def build_user_prompt(scenario: dict) -> str:
    inp = scenario.get("input", {})
    parts = [inp.get("brief", "")]
    if inp.get("inbound_message"):
        parts.append("הודעת הפונה שיש להשיב לה:\n" + inp["inbound_message"])
    rc = scenario.get("real_context", {})
    if rc.get("excerpt_or_data"):
        parts.append(
            "הקשר אמיתי לשימושך (אין לסתור אותו ואין להמציא נתונים):\n"
            + rc["excerpt_or_data"]
        )
    return "\n\n".join(p for p in parts if p)


# --------------------------------------------------------------------------- #
# Run orchestration
# --------------------------------------------------------------------------- #

def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _judge_result_for(
    judge_model_id: str,
    registry: dict,
    scenario: dict,
    criteria: list[dict],
    output_text: str,
) -> dict:
    if judge_model_id == "mock":
        return judge.heuristic_judge(scenario, criteria, output_text)
    judge_cfg = registry[judge_model_id]
    return judge.run_llm_judge(judge_cfg, scenario, criteria, output_text)


def run_eval(
    categories: list[str],
    model_ids: list[str],
    prompt_versions: list[str],
    judge_model_id: str,
    run_slug: str = "run",
    results_dir: str | None = None,
) -> str:
    """Execute the eval matrix and write results. Returns the run directory."""
    registry = get_model_registry()
    rubrics = load_rubrics()
    results_root = results_dir or RESULTS_DIR

    timestamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"{timestamp}_{_slug(run_slug)}"
    run_dir = os.path.join(results_root, run_id)
    raw_dir = os.path.join(run_dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)

    rows = []
    for category in categories:
        criteria = rubrics[category]["criteria"]
        scenarios = load_scenarios(category)
        for scenario in scenarios:
            for version in prompt_versions:
                system_prompt = load_prompt(category, version)
                user_prompt = build_user_prompt(scenario)
                for model_id in model_ids:
                    row = _run_one(
                        registry,
                        criteria,
                        scenario,
                        category,
                        version,
                        model_id,
                        system_prompt,
                        user_prompt,
                        judge_model_id,
                        raw_dir,
                    )
                    rows.append(row)

    _write_summary_csv(os.path.join(run_dir, "summary.csv"), rows)
    _write_meta(
        run_dir,
        run_id,
        categories,
        model_ids,
        prompt_versions,
        judge_model_id,
    )
    return run_dir


def _run_one(
    registry,
    criteria,
    scenario,
    category,
    version,
    model_id,
    system_prompt,
    user_prompt,
    judge_model_id,
    raw_dir,
) -> dict:
    scenario_id = scenario["id"]
    record = {
        "scenario_id": scenario_id,
        "category": category,
        "prompt_version": version,
        "model_id": model_id,
        "judge_model": judge_model_id,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
    }
    row = {
        "scenario_id": scenario_id,
        "category": category,
        "prompt_version": version,
        "model_id": model_id,
        "status": "ok",
        "judge_mode": "",
        "overall_score": "",
        "final_score": "",
        "hard_fail": "",
        "human_score": "",
        "human_note": "",
        "must_avoid_violations": "",
        "overall_notes": "",
    }

    model_cfg = registry.get(model_id)
    if model_cfg is None:
        row["status"] = "unknown_model"
        record["status"] = "unknown_model"
        _write_raw(raw_dir, scenario_id, version, model_id, record)
        return row

    # 1) Generate.
    try:
        provider = providers.get_provider(model_cfg)
        output_text = provider.generate(system_prompt, user_prompt)
    except providers.MissingAPIKeyError as exc:
        row["status"] = "skipped_no_key"
        record.update(status="skipped_no_key", error=str(exc))
        _write_raw(raw_dir, scenario_id, version, model_id, record)
        return row
    except Exception as exc:  # network / provider error — record, do not crash run
        row["status"] = "provider_error"
        record.update(status="provider_error", error=str(exc))
        _write_raw(raw_dir, scenario_id, version, model_id, record)
        return row

    record["output"] = output_text

    # 2) Judge.
    try:
        judge_result = _judge_result_for(
            judge_model_id, registry, scenario, criteria, output_text
        )
    except judge.JudgeParseError as exc:
        row["status"] = "judge_parse_error"
        record.update(status="judge_parse_error", error=str(exc), judge_raw=exc.raw_text)
        _write_raw(raw_dir, scenario_id, version, model_id, record)
        return row
    except providers.MissingAPIKeyError as exc:
        row["status"] = "skipped_no_key"
        record.update(status="skipped_no_key", error=str(exc))
        _write_raw(raw_dir, scenario_id, version, model_id, record)
        return row
    except Exception as exc:
        row["status"] = "judge_error"
        record.update(status="judge_error", error=str(exc))
        _write_raw(raw_dir, scenario_id, version, model_id, record)
        return row

    record["judge_result"] = judge_result

    # 3) Score.
    scored = scoring.compute_scores(judge_result, criteria)
    record["scored"] = scored

    row.update(
        status="ok",
        judge_mode=scored["judge_mode"],
        overall_score=scored["overall_score"],
        final_score=scored["final_score"],
        hard_fail=scored["hard_fail"],
        must_avoid_violations="; ".join(scored["must_avoid_violations"]),
        overall_notes=scored["overall_notes"],
    )
    _write_raw(raw_dir, scenario_id, version, model_id, record)
    return row


def _write_raw(raw_dir, scenario_id, version, model_id, record):
    fname = f"{scenario_id}__{version}__{model_id}.json"
    with open(os.path.join(raw_dir, fname), "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)


def _write_summary_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in CSV_FIELDS})


def apply_human_score(
    run_id: str,
    scenario_id: str,
    model_id: str,
    prompt_version: str,
    human_score: float,
    note: str = "",
    results_dir: str | None = None,
) -> dict:
    """Attach a human 1-5 score to one result and recompute its final_score."""
    if not 1 <= float(human_score) <= 5:
        raise ValueError("human_score must be between 1 and 5")
    results_root = results_dir or RESULTS_DIR
    run_dir = os.path.join(results_root, run_id)
    raw_path = os.path.join(
        run_dir, "raw", f"{scenario_id}__{prompt_version}__{model_id}.json"
    )
    if not os.path.isfile(raw_path):
        raise FileNotFoundError(f"No result file: {raw_path}")

    with open(raw_path, encoding="utf-8") as fh:
        record = json.load(fh)
    judge_result = record.get("judge_result")
    if not judge_result:
        raise ValueError(f"Result {raw_path} has no judge_result to score against")

    criteria = load_rubrics()[record["category"]]["criteria"]
    scored = scoring.compute_scores(
        judge_result, criteria, human_score=float(human_score), human_note=note
    )
    record["scored"] = scored
    record["human_score"] = float(human_score)
    record["human_note"] = note
    with open(raw_path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)

    _update_summary_row(
        os.path.join(run_dir, "summary.csv"),
        scenario_id,
        prompt_version,
        model_id,
        scored,
    )
    return scored


def _update_summary_row(csv_path, scenario_id, prompt_version, model_id, scored):
    with open(csv_path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        if (
            row["scenario_id"] == scenario_id
            and row["prompt_version"] == prompt_version
            and row["model_id"] == model_id
        ):
            row["final_score"] = scored["final_score"]
            row["human_score"] = scored["human_score"]
            row["human_note"] = scored["human_note"]
    _write_summary_csv(csv_path, rows)


def _write_meta(run_dir, run_id, categories, model_ids, prompt_versions, judge_model_id):
    meta = {
        "run_id": run_id,
        "created_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "categories": categories,
        "models": model_ids,
        "prompt_versions": prompt_versions,
        "judge_model": judge_model_id,
    }
    with open(os.path.join(run_dir, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
