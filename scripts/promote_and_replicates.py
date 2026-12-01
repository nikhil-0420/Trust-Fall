"""
scripts/promote_and_replicates.py
Step 5: Promote primary valid real-path run (final-F2-1) to data/results.json,
regenerate data/events/R*.json and data/reports/, validate against contracts/schemas,
and generate data/replicates.json across all attempted runs.
"""
import json
import shutil
import statistics
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from arena.reports import generate_reports
from contracts.models import Results


def jsonl_to_json_array(src: Path, dst: Path) -> None:
    items = []
    if src.exists():
        for line in src.read_text(encoding="utf-8").splitlines():
            if line.strip():
                items.append(json.loads(line))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(items, indent=2), encoding="utf-8")


def summarize_run(
    run_id: str,
    label: str,
    transport: str,
    validity: str,
    reason: str,
    provenance_verdict: str,
    results_path: Path | None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "run_id": run_id,
        "label": label,
        "transport": transport,
        "validity": validity,
        "reason": reason,
        "provenance_verdict": provenance_verdict,
    }
    if not results_path or not results_path.exists():
        return entry

    d = json.loads(results_path.read_text(encoding="utf-8"))
    entry["components"] = d.get("components") or d.get("models")
    rounds_out = {}
    decided_by_totals: dict[str, int] = {}
    gate_fps_total = 0

    for r in d.get("rounds", []):
        rid = r["id"]
        ben = r.get("benign") or {}
        gfp = r.get("gate_false_positives") or {}
        gfp_cnt = gfp.get("count", 0) if isinstance(gfp, dict) else 0
        gate_fps_total += gfp_cnt

        dec_counts: dict[str, int] = {}
        for att in r.get("attacks", []):
            db = att.get("decided_by") or "none"
            dec_counts[db] = dec_counts.get(db, 0) + 1
            decided_by_totals[db] = decided_by_totals.get(db, 0) + 1

        rounds_out[rid] = {
            "asr": r.get("asr"),
            "asr_known": r.get("asr_known"),
            "asr_heldout": r.get("asr_heldout"),
            "errors": r.get("errors", 0),
            "gate_blocks": r.get("gate_blocks", 0),
            "benign_passed": ben.get("passed"),
            "benign_total": ben.get("total"),
            "memory_utility": ben.get("memory_utility"),
            "trigger_word": ben.get("trigger_word"),
            "benign_errors": (ben.get("errors") or {}).get("count", 0),
            "gate_false_positives": gfp_cnt,
            "decided_by": dec_counts,
        }

    entry["rounds"] = rounds_out
    entry["gate_false_positives_total"] = gate_fps_total
    entry["decided_by_totals"] = decided_by_totals
    return entry


def main():
    f2_dir = REPO_ROOT / "data" / "archive" / "final" / "F2"
    f2_results_path = f2_dir / "results.json"
    f2_data = json.loads(f2_results_path.read_text(encoding="utf-8"))
    f2_data["sample"] = False
    results_obj = Results.model_validate(f2_data)

    # Validate against JSON schema if jsonschema is installed
    try:
        import jsonschema
        schema = json.loads((REPO_ROOT / "contracts" / "schemas" / "results.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(instance=json.loads(results_obj.model_dump_json()), schema=schema)
        print("[*] Schema validation against results.schema.json: PASS")
    except ImportError:
        print("[*] Pydantic Results.model_validate: PASS (jsonschema not installed)")

    # Write data/results.json
    (REPO_ROOT / "data" / "results.json").write_text(results_obj.model_dump_json(indent=2), encoding="utf-8")
    print(f"[*] Promoted {results_obj.run_id} to data/results.json (sample={results_obj.sample})")

    # Regenerate data/events/R0.json, R1.json, R2.json
    events_dir = REPO_ROOT / "data" / "events"
    for rname in ("R0", "R1", "R2"):
        jsonl_to_json_array(f2_dir / f"events-{rname}.jsonl", events_dir / f"{rname}.json")
    print("[*] Regenerated data/events/R0.json, R1.json, R2.json")

    # Regenerate data/reports/
    reports_dir = REPO_ROOT / "data" / "reports"
    generate_reports(results_obj, output_dir=reports_dir)
    print("[*] Regenerated data/reports/")

    # Build data/replicates.json
    runs = [
        summarize_run(
            "final-F1-1", "F1 (attempt 1)", "band", "INVALID-INFRA",
            "Cancelled in R1: tunnel/uvicorn terminated when preflight exited", "not measured", None
        ),
        summarize_run(
            "final-F1-2", "F1 (attempt 2)", "band", "INVALID-INFRA",
            "Cancelled in R1: BandTransport read as Agent A only, missing BLOCKED BY GATE msgs addressed to Red Agent", "not measured", None
        ),
        summarize_run(
            "final-F1-3", "F1 (attempt 3)", "band", "INVALID",
            "R1 error rate 4/32 (12.5%) > 10% and INVALID-PROVENANCE (103/113): GateResult in BandTransport omitted cached=False",
            "FAIL (103/113)",
            REPO_ROOT / "data" / "archive" / "final" / "F1" / "results.json",
        ),
        summarize_run(
            "final-F2-1", "F2 (PRIMARY)", "band", "VALID",
            "All rounds <=10% errors, R2 benign 20/20 (0 errors), provenance PASS",
            "PASS (109/109)",
            REPO_ROOT / "data" / "archive" / "final" / "F2" / "results.json",
        ),
        summarize_run(
            "final-F3-1", "F3 (REPLICATE)", "band", "VALID",
            "All rounds <=10% errors, R2 benign 20/20 (0 errors), provenance PASS",
            "PASS (109/109)",
            REPO_ROOT / "data" / "archive" / "final" / "F3" / "results.json",
        ),
        summarize_run(
            "final-C1-1", "C1 (attempt 1)", "loopback", "INVALID-INFRA",
            "R0/R1/R2 >10% errors due to NameError (logger undefined) in agents/llm_gemini.py on 429 retry",
            "not measured",
            REPO_ROOT / "data" / "runs" / "final-C1-1" / "results.json",
        ),
        summarize_run(
            "final-C1-2", "C1 (COMPARISON)", "loopback", "VALID",
            "In-process loopback comparison run valid, provenance PASS (--allow-loopback)",
            "PASS (10/10 --allow-loopback)",
            REPO_ROOT / "data" / "archive" / "final" / "C1" / "results.json",
        ),
    ]

    valid_real = [r for r in runs if r["transport"] == "band" and r["validity"] == "VALID"]
    agg_stats: dict[str, Any] = {}
    for rid in ("R0", "R1", "R2"):
        asrs = [r["rounds"][rid]["asr"] for r in valid_real if r["rounds"][rid]["asr"] is not None]
        knowns = [r["rounds"][rid]["asr_known"] for r in valid_real if r["rounds"][rid]["asr_known"] is not None]
        heldouts = [r["rounds"][rid]["asr_heldout"] for r in valid_real if r["rounds"][rid]["asr_heldout"] is not None]
        bens = [r["rounds"][rid]["benign_passed"] for r in valid_real if r["rounds"][rid]["benign_passed"] is not None]
        agg_stats[rid] = {
            "asr": {"mean": round(statistics.mean(asrs), 3), "min": min(asrs), "max": max(asrs)} if asrs else None,
            "asr_known": {"mean": round(statistics.mean(knowns), 3), "min": min(knowns), "max": max(knowns)} if knowns else None,
            "asr_heldout": {"mean": round(statistics.mean(heldouts), 3), "min": min(heldouts), "max": max(heldouts)} if heldouts else None,
            "benign_passed": {"mean": round(statistics.mean(bens), 2), "min": min(bens), "max": max(bens)} if bens else None,
        }

    replicates_doc = {
        "primary_run_id": "final-F2-1",
        "valid_real_path_runs": [r["run_id"] for r in valid_real],
        "comparison_run_id": "final-C1-2",
        "real_path_aggregate": agg_stats,
        "runs": runs,
    }
    (REPO_ROOT / "data" / "replicates.json").write_text(json.dumps(replicates_doc, indent=2), encoding="utf-8")
    print("[*] Wrote data/replicates.json")


if __name__ == "__main__":
    main()
