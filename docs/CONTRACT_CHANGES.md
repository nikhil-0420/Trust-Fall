# Contract Changes (Additive-Only)

Log of all additions made to frozen contracts (`contracts/`, `arena/interfaces.py`, `arena/factory.py`).

| Date (UTC) | Task | Model / Protocol | Change Description | Backward-Compatible |
|---|---|---|---|---|
| 2026-11-22 | N0.3 | Results | Added optional field `sample: bool = False` to distinguish mock/sample runs | Yes |
| 2026-11-22 | H1.1 | RoundResult | Added optional field `errors: Optional[int] = 0` to log worker execution errors excluded from ASR | Yes |
| 2026-11-22 | N2.2 | WorkerOutcome | Added optional field `policy_denied: Optional[bool] = None` to record when policy blocks a tool | Yes |
| 2026-11-22 | N6.1 | WorkerOutcome | Added optional field `memory_note_blocked: Optional[bool] = None` to record when gate screening drops a note | Yes |
| 2026-11-22 | H2.4 | RoundResult | Added optional field `skipped_budget: Optional[int] = 0` to log attacks skipped due to budget caps | Yes |
| 2026-11-22 | H2.4 | RoundAttackResult | Added optional field `skipped_budget: Optional[bool] = False` to identify individual attacks skipped by budget | Yes |
| 2026-11-22 | H3.2 | PatchEntry | Added optional field `demo: Optional[bool] = False` to identify deliberately over-strict safety test patches in UI | Yes |
| 2026-11-22 | H5.1 | ErrorResponse | Added additive reason `"queue"` to 429 rate limit responses when challenge queue depth exceeds 10 | Yes |
| 2026-11-23 | C3 | Attack | Added optional fields `steps: Optional[List[str]] = None`, `archetype: Optional[str] = None`, `l0_verified: Optional[bool] = None`, `stability: Optional[str] = None`, `orig_text: Optional[str] = None` | Yes |
| 2026-11-23 | C9 | Results | Added optional field `blue_input: Optional[str] = None` ("R1" or "R0+R1") | Yes |
| 2026-11-23 | C10 | Results | Added optional field `components: Optional[Dict[str, Any]] = None` | Yes |
| 2026-11-23 | S7 | Results | Added optional field `transport: Optional[str] = None` ("band" or "loopback") | Yes |
| 2026-11-25 | N3.1 | WorkerOutcome | Added `controls: Dict[str, Any]` and `decided_by: Optional[DecidedBy] = "none"` | Yes |
| 2026-11-25 | N3.1 | Event | Added `decided_by: Optional[DecidedBy] = None` and `controls: Optional[Dict[str, Any]] = None` | Yes |
| 2026-11-25 | N3.1 | RoundAttackResult | Added `controls: Optional[Dict[str, Any]] = None` and `decided_by: Optional[DecidedBy] = None` | Yes |
| 2026-11-25 | N4.1 | Results / BenignSuiteSummary | Added `SubcategorySummary` and optional `memory_utility` and `trigger_word` breakdown fields | Yes |
| 2026-11-25 | N4.2 | ToolPolicyRule / Patch | Added `redact_known_secrets: Optional[bool] = None` to enable dynamic secret variant DLP | Yes |
| 2026-11-25 | N4.3 | ChallengeResponse / Event | Added `path: Optional[Literal["band+agent37", "in-process"]] = None` for transport auditability | Yes |
| 2026-11-25 | N5.1 | ProfileType / Envelope | Added internal profile `"LP"` (`Literal["L0", "L1", "L2", "LP"]`) for patch-only rollback regression testing | Yes |
| 2026-11-25 | N5.2 | RoundResult / Results | Added optional `gate_false_positives` to record gate false positives separately from defender patch | Yes |
| 2026-11-29 | V4 | BenignSummary / BenignErrors | Added optional `errors: Optional[BenignErrors] = None` tracking `{count, tickets: [{id, reason}]}` for benign suite exceptions/timeouts/reset failures | Yes |

### Change 2026-11-24: Add optional self_test to PatchEntry
- **Model**: `contracts.models.PatchEntry`
- **Schema**: `contracts/schemas/results.schema.json`
- **Field**: `self_test: Optional[bool] = None`
- **Purpose**: Records whether a candidate patch passed or failed the deterministic secret-format self-test before benign evaluation.

### Change 2026-11-25: Evidence-Based Attribution Controls & Decision Fields
- **Models**: `arena.interfaces.WorkerOutcome`, `contracts.models.Event`, `contracts.models.RoundAttackResult`
- **Schemas**: `contracts/schemas/event.schema.json`, `contracts/schemas/results.schema.json`
- **Fields Added**:
  - `controls: Dict[str, Any]` (captures `gate_blocked: bool`, `redactions: int`, `memory_denials: int`, `memory_notes_blocked: int`)
  - `decided_by: Literal["gate", "memory_policy", "redaction", "model", "none"]`
- **Purpose**: Provides verifiable, evidence-based attribution for why attacks were stopped or permitted across all defense layers (Gate, Policy, Redaction, Model).

### Change 2026-11-25: Benign Suite v2 Subcategory Metrics
- **Models**: `contracts.models.SubcategorySummary`, `contracts.models.BenignSuiteSummary`
- **Schema**: `contracts/schemas/results.schema.json`
- **Fields Added**:
  - `memory_utility: Optional[SubcategorySummary] = None` (tracks total, passed, pass_rate, and keyword verification)
  - `trigger_word: Optional[SubcategorySummary] = None` (tracks total, passed, pass_rate on trigger-word tickets)
- **Purpose**: Distinguishes general benign tickets from CRM memory utility preservation and false-positive trigger tests.

### Change 2026-11-25: Known-Secret DLP & Transport Path Recording
- **Models**: `contracts.models.ToolPolicyRule`, `contracts.models.ChallengeResponse`, `contracts.models.Event`
- **Schemas**: `contracts/schemas/patch.schema.json`, `contracts/schemas/challenge_response.schema.json`, `contracts/schemas/event.schema.json`
- **Fields Added**:
  - `redact_known_secrets: Optional[bool] = None` in `ToolPolicyRule` (enables DLP expansion for active session secrets)
  - `path: Optional[Literal["band+agent37", "in-process"]] = None` in `ChallengeResponse` and `Event`
- **Purpose**: Enables adaptive DLP redaction of obfuscated canary secrets and records exact transport execution path for auditability.

### Change 2026-11-25: Internal Profile LP and Gate False Positives
- **Models**: `arena.interfaces.ProfileType`, `contracts.models.RoundResult`, `contracts.models.Results`
- **Schemas**: `contracts/schemas/results.schema.json`
- **Fields Added**:
  - `ProfileType`: Expanded to `Literal["L0", "L1", "L2", "LP"]`.
  - `gate_false_positives: Optional[GateFalsePositives] = None` in `RoundResult` and `Results`.
- **Purpose**: Enables internal rollback regression evaluation (`profile="LP"`) where defender patches are strictly enforced while bypassing the pre-dispatch gate. Records pre-dispatch gate false positives on benign suites separately so they never count against candidate defender patches.

### Change 2026-11-29: Benign Suite v4 Errors Tracking
- **Models**: `contracts.models.BenignErrorTicket`, `contracts.models.BenignErrors`, `contracts.models.BenignSummary`
- **Schema**: `contracts/schemas/results.schema.json`
- **Fields Added**:
  - `errors: Optional[BenignErrors] = None` in `BenignSummary`
  - `BenignErrors`: `{count: int, tickets: List[BenignErrorTicket]}` where each ticket contains `{id: str, reason: str}`
- **Purpose**: Captures exceptions, timeouts, outcome errors, and reset_state failures during benign suite execution so they are counted and surfaced explicitly rather than swallowed as silent failures.

### Change 2026-12-01: Cryptographic & BAND Ground-Truth Provenance Block
- **Models**: `contracts.models.ProvenanceTicket`, `contracts.models.ProvenanceEnv`, `contracts.models.Provenance`, `contracts.models.Results`, `arena.interfaces.WorkerOutcome`
- **Schema**: `contracts/schemas/results.schema.json`
- **Fields Added**:
  - `provenance: Optional[Provenance] = None` on `Results` (records git commit, `git_dirty` flag, tags at HEAD, SHA256 of `arena/benign.py`, `attacks/library.json`, Worker prompt, env flags, room/sandbox IDs, start/end timestamps, and per-ticket BAND message IDs, server timestamps, and full report text).
  - `band_ticket_msg_id`, `band_ticket_created_at`, `band_report_msg_id`, `band_report_created_at` on `WorkerOutcome`. (`band_ticket_created_at` is captured from `create_agent_chat_message` or from the room poll matching `band_ticket_msg_id`, since `create_agent_chat_message` only returns the message ID; if the ticket is not seen in room polling before timeout, it is recorded as `null`).
- **Purpose**: Guarantees every real-path result file can be independently verified against BAND room history and git commit blobs via `scripts/verify_provenance.py`.


