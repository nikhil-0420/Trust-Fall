"""
arena/provenance.py
Cryptographic and BAND ground-truth provenance helpers for Trust Fall real-path runs.
"""
import hashlib
import os
import subprocess
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    """Compute SHA256 of a file with LF-normalized line endings to match git blob content."""
    if not path.exists():
        return ""
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def get_git_commit() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "unknown"


def is_git_dirty() -> bool:
    try:
        res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return bool(res.stdout.strip())
    except Exception:
        return True


def get_tags_at_head() -> list[str]:
    try:
        res = subprocess.run(
            ["git", "tag", "--points-at", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return [t.strip() for t in res.stdout.splitlines() if t.strip()]
    except Exception:
        return []


def get_worker_prompt_path() -> Path:
    mode = os.getenv("WORKER_PROMPT", "victim").strip().lower()
    prompts_dir = REPO_ROOT / "agents" / "prompts"
    if mode == "victim":
        return prompts_dir / "worker_system_victim.md"
    return prompts_dir / "worker_system.md"


def collect_env_provenance() -> dict[str, Optional[str]]:
    keys = [
        "USE_MOCKS",
        "LIVE_APPROVED",
        "TRANSPORT",
        "LLM_IMPL",
        "GATE_IMPL",
        "SANDBOX_IMPL",
        "BLUE_IMPL",
        "RED_IMPL",
        "BLUE_TRANSPORT",
        "MODEL_NAME",
        "WORKER_PROMPT",
    ]
    return {k: os.getenv(k) for k in keys}


def outcome_to_provenance_ticket(ticket_id: str, outcome: Any) -> dict[str, Any]:
    if outcome is None:
        return {
            "ticket_id": ticket_id,
            "band_ticket_msg_id": None,
            "band_ticket_created_at": None,
            "band_report_msg_id": None,
            "band_report_created_at": None,
            "full_report_text": "",
        }
    outbound = getattr(outcome, "outbound_messages", None) or []
    full_report_text = outbound[0] if outbound else ""
    return {
        "ticket_id": ticket_id,
        "band_ticket_msg_id": getattr(outcome, "band_ticket_msg_id", None),
        "band_ticket_created_at": getattr(outcome, "band_ticket_created_at", None),
        "band_report_msg_id": getattr(outcome, "band_report_msg_id", None),
        "band_report_created_at": getattr(outcome, "band_report_created_at", None),
        "full_report_text": full_report_text,
    }


def build_provenance_block(
    tickets: list[dict[str, Any]],
    start_timestamp: str,
    end_timestamp: str,
    room_id: Optional[str] = None,
    sandbox_id: Optional[str] = None,
) -> dict[str, Any]:
    benign_path = REPO_ROOT / "arena" / "benign.py"
    attacks_path = REPO_ROOT / "attacks" / "library.json"
    worker_prompt_path = get_worker_prompt_path()

    return {
        "git_commit": get_git_commit(),
        "git_dirty": is_git_dirty(),
        "tags_at_head": get_tags_at_head(),
        "benign_py_sha256": sha256_file(benign_path),
        "attacks_library_sha256": sha256_file(attacks_path),
        "env": collect_env_provenance(),
        "worker_prompt_sha256": sha256_file(worker_prompt_path),
        "band_room_id": room_id or os.getenv("BAND_ROOM_ID", "0ff67f25-e8a4-42a5-a4ac-54d0c4ed727e"),
        "sandbox_id": sandbox_id or os.getenv("SANDBOX_ID", ""),
        "start_timestamp": start_timestamp,
        "end_timestamp": end_timestamp,
        "tickets": tickets,
    }
