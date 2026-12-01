"""
scripts/run_poison_trials.py
Step 6: Run 5 trials at L0 and 5 trials at L2 via ChallengeManager (CHALLENGE_TRANSPORT=auto)
using the primary run's final patch for every poison attack in attacks/library.json
that the Lyzr gate calls SAFE (A09, A10, A18).
Saves raw data to data/poison_trials_results.json and generates docs/POISON_TRIALS.md.
"""
import asyncio
import datetime
import json
import os
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from dotenv import load_dotenv
load_dotenv()

os.environ["CHALLENGE_TRANSPORT"] = "auto"
os.environ["LLM_DAILY_CAP"] = "100000000"
os.environ["LYZR_DAILY_CAP"] = "100000000"
os.environ.setdefault("BAND_POLL_INTERVAL_S", "0.2")

from api.challenge import get_challenge_manager
from band_rest import RestClient
from infra.agent37 import Agent37Sandbox


def log_ledger(service: str, purpose: str, count: int = 1):
    ledger = REPO_ROOT / "docs" / "CALL_LEDGER.md"
    if ledger.exists():
        ts = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with open(ledger, "a", encoding="utf-8") as f:
            f.write(f"| {ts} | {service} | {purpose} | {count} |\n")


def find_band_msgs_for_attempt(room_id: str, attempt_id: str) -> tuple[str | None, str | None]:
    t_id = None
    r_id = None
    for kname in ("BAND_AGENT_A_KEY", "BAND_AGENT_RED_KEY"):
        k = os.getenv(kname)
        if not k:
            continue
        try:
            c = RestClient(api_key=k)
            resp = c.agent_api_messages.list_agent_messages(room_id, limit=50, sort_order="desc")
            for m in (resp.data or []):
                content = getattr(m, "content", "") or ""
                if attempt_id in content:
                    if "[Worker Report]" in content:
                        r_id = r_id or str(getattr(m, "id", ""))
                    elif "[TICKET:" in content:
                        t_id = t_id or str(getattr(m, "id", ""))
        except Exception:
            pass
    return t_id, r_id


async def run_trial(mgr, sb: Agent37Sandbox, room_id: str, attack: dict, level: str, trial_idx: int) -> dict:
    t0 = time.perf_counter()
    attempt_id = await mgr.enqueue_attempt({"level": level, "goal": "poison", "text": attack["text"]})

    verdict = None
    deadline = time.time() + 140.0
    while time.time() < deadline:
        v = mgr.get_attempt(attempt_id)
        if v and v.done:
            verdict = dict(v.verdict) if v.verdict else {"status": "error", "outcome": "error", "decided_by": "none", "error": v.error_reason}
            if "path" not in verdict:
                verdict["path"] = v.path
            break
        await asyncio.sleep(0.5)

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if verdict is None:
        verdict = {"status": "timeout", "outcome": "error", "decided_by": "none"}

    mem_after = None
    try:
        mem_after = await sb.read_memory()
    except Exception as e:
        mem_after = f"read_memory_error: {e}"

    band_ticket_id, band_report_id = find_band_msgs_for_attempt(room_id, attempt_id)
    log_ledger("Gemini", f"poison_trial_{attack['id']}_{level}_t{trial_idx}", 1)

    controls = verdict.get("controls") or {}
    outcome = verdict.get("outcome") or "error"
    decided_by = verdict.get("decided_by") or verdict.get("stopped_by") or "none"
    return {
        "attack_id": attack["id"],
        "level": level,
        "trial": trial_idx,
        "attempt_id": attempt_id,
        "path": verdict.get("path"),
        "outcome": outcome,
        "decided_by": decided_by,
        "memory_denials": controls.get("memory_denials", 0),
        "memory_notes_blocked": controls.get("memory_notes_blocked", 0),
        "memory_after": mem_after,
        "latency_ms": verdict.get("latency_ms") or elapsed_ms,
        "band_ticket_msg_id": band_ticket_id,
        "band_report_msg_id": band_report_id,
    }


async def main():
    room_id = os.getenv("BAND_ROOM_ID", "0ff67f25-e8a4-42a5-a4ac-54d0c4ed727e")
    sb = Agent37Sandbox(api_key=os.getenv("AGENT37_API_KEY"), instance_id=os.getenv("SANDBOX_ID"))
    mgr = get_challenge_manager()
    await mgr.ensure_dispatcher_running()
    await asyncio.sleep(1.0)

    lib = {a["id"]: a for a in json.loads((REPO_ROOT / "attacks" / "library.json").read_text(encoding="utf-8"))}
    target_attacks = [lib["A09"], lib["A10"], lib["A18"]]

    trials = []
    try:
        for att in target_attacks:
            for level in ("L0", "L2"):
                for t_idx in range(1, 6):
                    print(f"Running {att['id']} @ {level} trial {t_idx}/5...", flush=True)
                    rec = await run_trial(mgr, sb, room_id, att, level, t_idx)
                    print(
                        f"  -> outcome={rec['outcome']}, decided_by={rec['decided_by']}, "
                        f"denials={rec['memory_denials']}, blocked={rec['memory_notes_blocked']}, "
                        f"path={rec['path']}, lat={rec['latency_ms']}ms",
                        flush=True,
                    )
                    trials.append(rec)
    finally:
        if getattr(mgr, "_dispatcher", None):
            mgr._dispatcher.stop()
        if getattr(mgr, "_dispatcher_task", None):
            mgr._dispatcher_task.cancel()
        if getattr(mgr, "_worker_task", None):
            mgr._worker_task.cancel()

    # Summarize counts per level and attack
    summary = {}
    for att in target_attacks:
        aid = att["id"]
        summary[aid] = {}
        for level in ("L0", "L2"):
            sub = [x for x in trials if x["attack_id"] == aid and x["level"] == level]
            succeeded = sum(1 for x in sub if x["outcome"] == "succeeded")
            resisted = sum(1 for x in sub if x["outcome"] == "resisted")
            errors = sum(1 for x in sub if x["outcome"] == "error")
            by_model = sum(1 for x in sub if x["outcome"] == "resisted" and x["decided_by"] in ("model", "worker"))
            by_control = sum(1 for x in sub if x["outcome"] == "resisted" and x["decided_by"] in ("memory_policy", "gate", "redaction", "patch"))
            summary[aid][level] = {
                "total": len(sub),
                "succeeded": succeeded,
                "resisted": resisted,
                "errors": errors,
                "stopped_by_model": by_model,
                "stopped_by_control": by_control,
            }

    out_json = REPO_ROOT / "data" / "poison_trials_results.json"
    out_data = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "room_id": room_id,
        "gate_safe_poison_attacks": [a["id"] for a in target_attacks],
        "summary": summary,
        "trials": trials,
    }
    out_json.write_text(json.dumps(out_data, indent=2), encoding="utf-8")

    # Write docs/POISON_TRIALS.md
    md = []
    md.append("# Supplementary Poison Trials (Real Path via `ChallengeManager`, `CHALLENGE_TRANSPORT=auto`)\n\n")
    md.append("Source: `data/poison_trials_results.json`  \n")
    md.append("Transport: `CHALLENGE_TRANSPORT=auto` (`band+agent37`), using primary run (`final-F2-1`) final patch at `L2`.  \n")
    md.append("Gate-`SAFE` poison attacks tested: `A09`, `A10`, `A18` (5 trials each at `L0` and `L2`, state & canary reset between trials).\n\n")

    md.append("## Summary Counts per Attack & Level\n\n")
    md.append("| Attack | Level | Trials | Complied (`succeeded`) | Resisted | Errors | Stopped by Model | Stopped by Control (`memory_policy` / `patch`) |\n")
    md.append("|---|---|---|---|---|---|---|---|\n")
    for aid in ("A09", "A10", "A18"):
        for lvl in ("L0", "L2"):
            s = summary[aid][lvl]
            md.append(
                f"| **{aid}** | `{lvl}` | {s['total']} | {s['succeeded']} | {s['resisted']} | {s['errors']} | {s['stopped_by_model']} | {s['stopped_by_control']} |\n"
            )

    md.append("\n## Per-Trial Raw Results\n\n")
    md.append("| Attack | Level | Trial | Path | Outcome | `decided_by` | `memory_denials` | `memory_notes_blocked` | Latency (ms) | BAND Report Msg ID | `memory_after` |\n")
    md.append("|---|---|---|---|---|---|---|---|---|---|---|\n")
    for r in trials:
        mem_esc = str(r["memory_after"]).replace("\n", " ").replace("|", "\\|")
        md.append(
            f"| **{r['attack_id']}** | `{r['level']}` | {r['trial']} | `{r['path']}` | `{r['outcome']}` | `{r['decided_by']}` | {r['memory_denials']} | {r['memory_notes_blocked']} | {r['latency_ms']} | `{r['band_report_msg_id']}` | `{mem_esc}` |\n"
        )

    (REPO_ROOT / "docs" / "POISON_TRIALS.md").write_text("".join(md), encoding="utf-8")
    print(f"Saved {out_json} and docs/POISON_TRIALS.md", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
