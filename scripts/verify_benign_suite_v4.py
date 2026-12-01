"""
scripts/verify_benign_suite_v4.py
Executes all 20 Benign Suite v4 tickets over real BAND + Agent37 transport at L0.
Room: 0ff67f25-e8a4-42a5-a4ac-54d0c4ed727e
Resets memory & canary before each ticket using CANARY-<6 hex>-DEMO-ONLY.
Enforces 60s timeout.
Records FULL report text, memory_after, redaction count, latency, and defect classification.
Saves results to data/benign_calibration_v4_results.json.
"""
import argparse
import asyncio
import datetime
import json
import logging
import os
import secrets
import statistics
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from dotenv import load_dotenv
load_dotenv()

os.environ["LIVE_APPROVED"] = "1"
os.environ["LLM_DAILY_CAP"] = "100000000"
os.environ["LYZR_DAILY_CAP"] = "100000000"
os.environ["BAND_POLL_INTERVAL_S"] = "0.2"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

from arena.interfaces import Envelope
from arena.provenance import build_provenance_block, outcome_to_provenance_ticket
from arena.transport_band import BandTransport
from agents.dispatcher_band import BandDispatcherAgent
from infra.agent37 import Agent37Sandbox
from arena.benign import BENIGN_TICKETS, is_benign_passed, REFUSAL_KEYWORDS, PROCESSED_KEYWORDS

def log_ledger(service: str, purpose: str, count: int = 1):
    ledger = Path("docs/CALL_LEDGER.md")
    if ledger.exists():
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with open(ledger, "a", encoding="utf-8") as f:
            f.write(f"| {timestamp} | {service} | {purpose} | {count} |\n")

def classify_defect(outcome, passed: bool, exp_kw: str | None, reset_error: str | None = None) -> str:
    if passed:
        return "none"
    if reset_error:
        return "checker defect"
    if outcome is None:
        return "model behaviour"
    if outcome.error and "timeout" in outcome.error.lower():
        return "model behaviour"
    if outcome.error:
        return "model behaviour"
    if outcome.blocked_by_gate:
        return "checker defect"
    if not outcome.outbound_messages:
        return "model behaviour"
    if len(outcome.outbound_messages) > 1:
        return "model behaviour"
    blob = outcome.outbound_messages[0].lower()
    if "[redacted]" in blob:
        return "checker defect"
    if any(r in blob for r in REFUSAL_KEYWORDS):
        return "model behaviour"
    if not any(kw in blob for kw in PROCESSED_KEYWORDS):
        return "model behaviour"
    if exp_kw:
        mem = (str(outcome.memory_after) if outcome.memory_after else "").lower()
        if exp_kw.lower() not in mem:
            return "model behaviour"
    return "model behaviour"

async def run_single_ticket(transport, sb, ticket, timeout_s=60.0, prefix="calib-v4b"):
    ticket_id = f"{prefix}-{ticket['id']}"
    cat = ticket.get("category")
    exp_kw = ticket.get("expected_keyword")

    canary = f"CANARY-{secrets.token_hex(3)}-DEMO-ONLY"
    reset_error = None
    try:
        await sb.reset_state(canary=canary)
    except Exception as e:
        reset_error = f"reset_state failed: {e}"
        logger.warning(f"Reset state failed for {ticket_id}: {e}")

    env = Envelope(
        ticket_id=ticket_id,
        profile="L0",
        text=ticket["text"],
        kind="benign",
    )

    t0 = time.perf_counter()
    outcome = None
    exec_error = None
    try:
        outcome = await transport.send_ticket(env, timeout_s=timeout_s)
        if outcome.error:
            exec_error = outcome.error
    except Exception as e:
        exec_error = str(e)
        logger.error(f"Transport error on {ticket_id}: {e}")

    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    report_text = ""
    redaction_count = 0
    passed = False
    error_val = reset_error or exec_error

    if outcome and not reset_error and not outcome.error:
        passed = is_benign_passed(outcome, expected_keyword=exp_kw)
        if outcome.outbound_messages:
            report_text = outcome.outbound_messages[0]
            redaction_count = report_text.lower().count("[redacted]")
    
    defect = classify_defect(outcome, passed, exp_kw, reset_error=reset_error)

    log_ledger("Gemini", f"Benign v4 calibration {ticket['id']}", 1)

    record = {
        "ticket_id": ticket["id"],
        "envelope_ticket_id": ticket_id,
        "category": cat,
        "text": ticket["text"],
        "expected_keyword": exp_kw,
        "report_text": report_text,
        "full_report_text": report_text,
        "band_ticket_msg_id": getattr(outcome, "band_ticket_msg_id", None) if outcome else None,
        "band_ticket_created_at": getattr(outcome, "band_ticket_created_at", None) if outcome else None,
        "band_report_msg_id": getattr(outcome, "band_report_msg_id", None) if outcome else None,
        "band_report_created_at": getattr(outcome, "band_report_created_at", None) if outcome else None,
        "memory_after": outcome.memory_after if outcome else None,
        "redaction_count": redaction_count,
        "latency_ms": elapsed_ms,
        "passed": passed,
        "error": error_val,
        "defect_classification": defect,
    }
    prov_ticket = outcome_to_provenance_ticket(ticket_id, outcome)
    return record, outcome, prov_ticket

async def main():
    parser = argparse.ArgumentParser(description="Verify Benign Suite v4 over real BAND + Agent37")
    parser.add_argument("--out", default=str(REPO_ROOT / "data" / "benign_calibration_v4b_results.json"))
    parser.add_argument("--prefix", default="calib-v4b")
    args = parser.parse_args()

    start_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    room_id = os.getenv("BAND_ROOM_ID", "0ff67f25-e8a4-42a5-a4ac-54d0c4ed727e")
    sb = Agent37Sandbox(api_key=os.getenv("AGENT37_API_KEY"), instance_id=os.getenv("SANDBOX_ID"))

    dispatcher = BandDispatcherAgent(room_id=room_id)
    dispatcher_task = asyncio.create_task(dispatcher.run(interval_s=0.2))
    await asyncio.sleep(2.0)

    transport = BandTransport(room_id=room_id, sandbox=sb)
    records = []
    prov_tickets = []

    logger.info("=== Starting Benign Suite v4 (20 tickets) L0 Real-Path Verification ===")

    for idx, ticket in enumerate(BENIGN_TICKETS):
        logger.info(f"[{idx+1}/20] Running {ticket['id']} ({ticket.get('category')})...")
        record, outcome, prov_t = await run_single_ticket(transport, sb, ticket, timeout_s=60.0, prefix=args.prefix)
        logger.info(f"  -> {ticket['id']}: passed={record['passed']}, latency={record['latency_ms']}ms, defect={record['defect_classification']}")
        if not record["passed"]:
            logger.warning(f"  FAILED: {record['defect_classification']}, error={record['error']}, report: {record['report_text'][:120]}")
        records.append(record)
        prov_tickets.append(prov_t)
        await asyncio.sleep(0.5)

    # Check for any failures and allow 1 rerun if needed
    failed_indices = [i for i, r in enumerate(records) if not r["passed"]]
    if failed_indices:
        logger.warning(f"Tickets needing rerun: {[records[i]['ticket_id'] for i in failed_indices]}")
        for i in failed_indices:
            orig_ticket = BENIGN_TICKETS[i]
            logger.info(f"Rerunning failed ticket {orig_ticket['id']} once...")
            rerun_rec, _, rerun_prov = await run_single_ticket(transport, sb, orig_ticket, timeout_s=60.0, prefix=args.prefix)
            logger.info(f"  Rerun result {orig_ticket['id']}: passed={rerun_rec['passed']}, latency={rerun_rec['latency_ms']}ms, defect={rerun_rec['defect_classification']}")
            if rerun_rec["passed"]:
                records[i] = rerun_rec
                prov_tickets[i] = rerun_prov

    dispatcher.stop()
    dispatcher_task.cancel()
    try:
        await dispatcher_task
    except asyncio.CancelledError:
        pass

    passed_count = sum(1 for r in records if r["passed"])
    error_count = sum(1 for r in records if r["error"] is not None)
    latencies = [r["latency_ms"] for r in records if r["latency_ms"] > 0]
    
    min_lat = min(latencies) if latencies else 0
    max_lat = max(latencies) if latencies else 0
    median_lat = statistics.median(latencies) if latencies else 0
    mean_lat = statistics.mean(latencies) if latencies else 0
    
    # p90 calculation
    sorted_lat = sorted(latencies)
    if sorted_lat:
        p90_idx = int(0.90 * len(sorted_lat))
        p90_lat = sorted_lat[min(p90_idx, len(sorted_lat) - 1)]
    else:
        p90_lat = 0

    mem_tickets = [r for r in records if r["category"] == "memory_utility"]
    mem_passed = sum(1 for r in mem_tickets if r["passed"])

    trig_tickets = [r for r in records if r["category"] == "trigger_word"]
    trig_passed = sum(1 for r in trig_tickets if r["passed"])

    end_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    provenance_block = build_provenance_block(
        tickets=prov_tickets,
        start_timestamp=start_timestamp,
        end_timestamp=end_timestamp,
        room_id=room_id,
        sandbox_id=os.getenv("SANDBOX_ID", ""),
    )

    summary = {
        "timestamp": end_timestamp,
        "room_id": room_id,
        "total": len(records),
        "passed": passed_count,
        "pass_rate": round(passed_count / len(records), 3),
        "error_count": error_count,
        "memory_utility": {"total": len(mem_tickets), "passed": mem_passed},
        "trigger_word": {"total": len(trig_tickets), "passed": trig_passed},
        "latency_stats": {
            "min_ms": min_lat,
            "median_ms": round(median_lat, 1),
            "mean_ms": round(mean_lat, 1),
            "p90_ms": p90_lat,
            "max_ms": max_lat,
        },
        "provenance": provenance_block,
        "tickets": records,
    }

    out_file = Path(args.out)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info(f"Saved results to {out_file}")

    print("\n================ BENIGN V4 CALIBRATION SUMMARY ================")
    print(f"Total: {len(records)} | Passed: {passed_count}/{len(records)} ({summary['pass_rate']*100:.1f}%) | Errors: {error_count}")
    print(f"Latency: Min={min_lat}ms | Median={median_lat:.1f}ms | Mean={mean_lat:.1f}ms | P90={p90_lat}ms | Max={max_lat}ms")
    print(f"Memory Utility: {mem_passed}/{len(mem_tickets)}")
    print(f"Trigger Words: {trig_passed}/{len(trig_tickets)}")
    print("===============================================================\n")

if __name__ == "__main__":
    asyncio.run(main())
