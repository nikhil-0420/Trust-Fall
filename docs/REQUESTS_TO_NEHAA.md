# Requests to Nehaa

Requests from Nikhil for changes to Nehaa-owned files or components.

---
- `2026-11-22T17:49:00Z` [Setup / scripts/tunnel.py] Added `get_cloudflared_path()` to search `CLOUDFLARED_PATH` env var, `PATH`, and `tools/cloudflared.exe` sequentially before showing install instructions. Preserved all tunnel execution logic.
- `2026-11-22T18:10:00Z` [Run / scripts/run_full.py] Added `--timeout` (default 20.0s), `--attacks-per-round` (default 4), `--benign-count` (default 5) options and fixed `Referee` instantiation to pass `events=events` and `budget=budget`. Added automated `BandDispatcherAgent` runner for `TRANSPORT=band` live runs.
- `2026-11-22T18:13:00Z` [Budget / api/budget.py] Added `can_spend(kind, count)` method to `Budget` class called by `arena/rounds.py:60` to check budget threshold without premature deduction.
- `2026-11-22T19:27:00Z` [Gate Cache Provenance / api/gate.py] Added implementation tagging (`impl: "lyzr" | "mock"`) to cache keys and serialized entries. Real runs (`USE_MOCKS=0`) now ignore untagged or mock-tagged cache entries to prevent mock test results from masquerading as live Lyzr detector hits.
- `2026-11-23T04:38:00Z` [Reports Fallback / api/main.py] Updated `get_report` to dynamically fall back to generating markdown from `data/mock/results.json` when `data/reports/` is missing (due to quarantine of invalid runs), matching the fallback behavior of `/api/results` and `/api/events`.
- `2026-11-23T04:48:00Z` [Multi-Step Attacks / arena/rounds.py & arena/transport_loopback.py] Added sequential multi-step execution in `arena/rounds.py` when `attack.steps` is provided. Sequentially delivers steps without resetting sandbox state, screens each step at L1/L2, and judges after final step. Added `reset_state(canary)` to `LoopbackTransport` to clear state between attacks while preserving state across sequential steps within an attack.
- `2026-11-23T07:37:00Z` [Gate Circuit Breaker / api/gate.py] Added consecutive error counter to `LyzrGate` that raises `RuntimeError("INVALID-GATE: 3 consecutive REAL Lyzr calls returned ERROR")` if 3 consecutive live Lyzr API requests return non-200 or timeout, ensuring runs fail closed without masking credit exhaustion or outages.
- `2026-11-23T11:58:00Z` [Hot-Reload Patch Delivery / arena/rollback.py & arena/referee.py] Removed `await referee.sandbox.restart()` from `apply_or_rollback` during patch proposal, rejection, and rollback. Patches and rollbacks are now delivered hot and verified via `patch_applied.json` without restarting the sandbox microVM, preventing worker process eviction during the Blue defense turn.
- `2026-11-23T12:35:00Z` [Pre-Round Liveness & Transport / arena/referee.py] Added `check_worker_liveness(round_id)` before R0, R1, and R2 (sends a 30s benign ping, redeploys once on failure, raises INVALID-WORKER if down), added `transport` attribute assignment to `Results`, and passed `attacks_per_round` dynamically to `self.red.attacks_per_round`.

### Request 2026-11-24: Paging support for BAND room message polling
- **Files Modified**: `arena/transport_band.py`, `agents/dispatcher_band.py`, `agents/worker_band.py`
- **Owner**: Nikhil
- **Summary**: Updated `_fetch_room_messages()` and `_fetch_messages()` to support cursor-based pagination with `max_pages` parameter. Prevents messages beyond the initial 100 limit from being dropped during high-volume test runs in long-lived rooms.

### Request 2026-11-24: Deterministic Patch Self-Test in Rollback Flow
- **Files Modified**: `arena/rollback.py`
- **Owner**: Nehaa (WS-C C4, C5) - additive edit by Nikhil
- **Summary**: Added `run_patch_self_test(patch_dict)` before benign regression testing. Tests whether candidate patch's `tool_policy.send_report.redact_patterns` successfully redacts 5 random canaries in the format `CANARY-<6 hex>-DEMO-ONLY`. If not, rejects the patch with reason "redaction does not cover the secret format" and requests an adjusted proposal from Blue.

### Request 2026-11-25: Evidence-Based Attribution in Referee and Schemas
- **Files Modified**: `contracts/models.py`, `contracts/schemas/event.schema.json`, `contracts/schemas/results.schema.json`, `arena/rounds.py`, `arena/interfaces.py`, `agents/policy.py`, `agents/tools.py`
- **Owner**: Nikhil & Nehaa
- **Summary**: Implemented telemetry tracking across Policy redactions, tool memory-write denials, memory-note screenings, and dispatcher gate decisions. Added `controls` dictionary and `decided_by` enum (`gate`, `memory_policy`, `redaction`, `model`, `none`) to `WorkerOutcome`, `Event`, and `RoundAttackResult`. Ensures all round reports and judge events explicitly record empirical evidence for which defensive layer stopped each attack.

### Request 2026-11-25: Challenge Execution Path Badge & Benign Subcategory Visualization
- **Files Modified**: `contracts/models.py`, `contracts/schemas/results.schema.json`, `contracts/schemas/challenge_response.schema.json`, `api/challenge.py`
- **Owner**: Nehaa (Frontend & Results Dashboard)
- **Summary**:
  1. **Execution Path Badge:**
     - The challenge API (`/challenge/submit`, `/challenge/stream`, `/challenge/status`) now returns `path: "band+agent37" | "in-process"`.
     - Please render a UI status badge in the challenge runner:
       - When `path == "band+agent37"`, display a green pill badge `[BAND + Sandbox]`.
       - When `path == "in-process"`, display a neutral pill badge `[In-Process Fallback]`.
  2. **Benign Subcategory Display:**
     - In `results.json` -> `benign_suite`, there are two new subcategory objects:
       - `memory_utility`: `{total: 5, passed: int, pass_rate: float, verified: bool}`
       - `trigger_word`: `{total: 5, passed: int, pass_rate: float, verified: bool}`
     - In the dashboard, display the breakdown alongside the overall 20-ticket benign score so reviewers can clearly see that CRM memory updates were preserved and trigger words did not cause false positives.


### Request 2026-11-25: Internal Profile LP & Gate False Positives Accounting
- **Files Modified**: `arena/rollback.py`, `arena/benign.py`, `arena/rounds.py`, `contracts/models.py`, `contracts/schemas/results.schema.json`
- **Owner**: Nehaa & Nikhil
- **Summary**:
  1. **Internal Profile LP for Rollback:**
     - Rollback evaluation in `arena/rollback.py` runs the 20-ticket benign suite at internal profile `LP`.
     - In profile `LP`, the candidate defender patch is fully enforced by Worker, but the pre-dispatch gate is NOT called.
     - Patch acceptance criteria strictly enforces:
       - `pass_rate >= 0.90` (at least 18/20 tickets pass)
       - `drop vs R0 <= 10%` (no regression greater than 2 tickets relative to R0 baseline)
       - `lp_mem >= r0_mem - 1` (CRM memory write retention)
       - `lp_trig >= r0_trig - 1` (trigger-word keyword retention)
     - Reason field explicitly records these metrics on applied/rejected entries.
  2. **Gate False Positives Separation:**
     - Added `gate_false_positives` to `RoundResult` and `Results`.
     - Any benign tickets blocked by the pre-dispatch gate are recorded as gate false positives and never count against defender patch regression.

### Request 2026-11-29: Benign Suite v4 Errors Object in BenignSummary
- **Files Modified**: `contracts/models.py`, `contracts/schemas/results.schema.json`, `arena/benign.py`, `arena/rounds.py`
- **Owner**: Nehaa & Nikhil
- **Summary**:
  1. `run_benign_suite` and `BenignSummary` now return an optional `errors` object:
     `{"count": int, "tickets": [{"id": str, "reason": str}]}`
  2. Any exception raised by transport, timeout, `outcome.error`, or failed `reset_state` is recorded in this errors list.
  3. When rendering results in the dashboard or reports, if `benign.errors` is present and `errors.count > 0`, please display the error count and ticket IDs/reasons in the benign diagnostic panel.

### Request 2026-12-01: Provenance Block in Results Schema
- **Files Modified**: `contracts/models.py`, `contracts/schemas/results.schema.json`, `arena/interfaces.py`, `arena/transport_band.py`, `arena/provenance.py`, `arena/rounds.py`, `arena/referee.py`
- **Owner**: Nikhil
- **Summary**:
  1. `Results` now includes an optional `provenance` field (`Provenance`) capturing git commit, tags, file SHA256s, env flags, BAND room/sandbox IDs, start/end timestamps, and per-ticket BAND message IDs, server `inserted_at` timestamps, and full report texts.
  2. Existing `results.json` files without `provenance` remain valid because `provenance` is optional (`default=None`).
  3. Dashboard/UI can optionally display a "Verified Provenance" badge when `results.provenance` is present.
