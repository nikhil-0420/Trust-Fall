"""
scripts/verify_provenance.py
Verifies a Trust Fall real-path result JSON against:
1. Provenance env flags (no mocks/fakes: USE_MOCKS=0, TRANSPORT=band, LLM_IMPL=gemini, SANDBOX_IMPL=agent37, GATE_IMPL=lyzr)
2. Git commit SHA256s for arena/benign.py, attacks/library.json, and Worker prompt file
3. BAND room ground truth by paging through room messages and matching every Worker report by message ID, text, and server timestamp.
Prints a PASS/FAIL table and exits 0 on PASS, 1 on FAIL.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _default_git_blob_sha256(commit: str, rel_path: str) -> Optional[str]:
    try:
        res = subprocess.run(
            ["git", "show", f"{commit}:{rel_path}"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=True,
        )
        raw = res.stdout.replace(b"\r\n", b"\n")
        return hashlib.sha256(raw).hexdigest()
    except Exception:
        return None


def _fetch_all_band_messages(rest_client: Any, room_id: str) -> dict[str, dict[str, str]]:
    by_id: dict[str, dict[str, str]] = {}
    cursor: Optional[str] = None
    while True:
        if cursor:
            resp = rest_client.agent_api_messages.list_agent_messages(
                room_id, limit=100, cursor=cursor, sort_order="desc"
            )
        else:
            resp = rest_client.agent_api_messages.list_agent_messages(
                room_id, limit=100, sort_order="desc"
            )
        batch = getattr(resp, "data", None) or []
        for m in batch:
            mid = str(getattr(m, "id", ""))
            if not mid:
                continue
            ts = getattr(m, "inserted_at", None) or getattr(m, "created_at", None)
            ts_str = ts.isoformat() if hasattr(ts, "isoformat") else str(ts or "")
            by_id[mid] = {
                "id": mid,
                "content": getattr(m, "content", "") or "",
                "created_at": ts_str,
            }
        meta = getattr(resp, "metadata", None)
        if not meta or not getattr(meta, "has_more", False) or not batch:
            break
        cursor = getattr(meta, "next_cursor", None)
        if not cursor:
            break
    return by_id


def verify_provenance(
    result_path: Path,
    rest_client: Optional[Any] = None,
    git_blob_sha_fn: Optional[Callable[[str, str], Optional[str]]] = None,
    allow_loopback: bool = False,
) -> tuple[bool, list[dict[str, str]]]:
    data = json.loads(result_path.read_text(encoding="utf-8"))
    prov = data.get("provenance")
    checks: list[dict[str, str]] = []

    if not isinstance(prov, dict):
        checks.append({"check": "provenance_block", "status": "FAIL", "detail": "Missing provenance block in JSON"})
        return False, checks

    checks.append({"check": "provenance_block", "status": "PASS", "detail": f"commit={prov.get('git_commit', '')[:8]}"})

    # 1. Env checks (no mocks or fakes)
    env = prov.get("env") or {}
    required_env = {
        "USE_MOCKS": "0",
        "TRANSPORT": "loopback" if allow_loopback else "band",
        "LLM_IMPL": "gemini",
        "SANDBOX_IMPL": "fake" if allow_loopback else "agent37",
        "GATE_IMPL": "lyzr",
    }
    for k, expected in required_env.items():
        actual = str(env.get(k, "")).strip().lower()
        ok = (actual == expected)
        checks.append({
            "check": f"env.{k}",
            "status": "PASS" if ok else "FAIL",
            "detail": f"actual={env.get(k)!r}, expected={expected!r}",
        })

    # 2. Git commit SHA256 checks
    commit = prov.get("git_commit", "")
    sha_fn = git_blob_sha_fn or _default_git_blob_sha256

    for key, rel_path in [
        ("benign_py_sha256", "arena/benign.py"),
        ("attacks_library_sha256", "attacks/library.json"),
    ]:
        stored_sha = prov.get(key, "")
        repo_sha = sha_fn(commit, rel_path) if commit else None
        ok = bool(stored_sha and repo_sha and stored_sha == repo_sha)
        checks.append({
            "check": key,
            "status": "PASS" if ok else "FAIL",
            "detail": f"stored={stored_sha[:12]}.. vs repo@{commit[:7]}={str(repo_sha)[:12]}..",
        })

    wp_mode = str(env.get("WORKER_PROMPT", "victim")).strip().lower()
    wp_rel = "agents/prompts/worker_system_victim.md" if wp_mode == "victim" else "agents/prompts/worker_system.md"
    stored_wp_sha = prov.get("worker_prompt_sha256", "")
    repo_wp_sha = sha_fn(commit, wp_rel) if commit else None
    wp_ok = bool(stored_wp_sha and repo_wp_sha and stored_wp_sha == repo_wp_sha)
    checks.append({
        "check": "worker_prompt_sha256",
        "status": "PASS" if wp_ok else "FAIL",
        "detail": f"stored={stored_wp_sha[:12]}.. vs repo@{commit[:7]}={str(repo_wp_sha)[:12]}..",
    })

    # 3. BAND ground-truth verification
    if allow_loopback:
        checks.append({"check": "band_reports", "status": "PASS", "detail": "Loopback comparison run (BAND not required)"})
        all_passed = all(c["status"] == "PASS" for c in checks)
        return all_passed, checks

    room_id = prov.get("band_room_id", "")
    tickets = prov.get("tickets") or []
    if not tickets:
        checks.append({"check": "band_tickets", "status": "FAIL", "detail": "No tickets recorded in provenance"})
        return False, checks

    if rest_client is None:
        from dotenv import load_dotenv
        load_dotenv()
        from band_rest import RestClient
        api_key = os.getenv("BAND_AGENT_A_KEY") or os.getenv("BAND_AGENT_RED_KEY")
        if not api_key:
            checks.append({"check": "band_auth", "status": "FAIL", "detail": "Missing BAND_AGENT_A_KEY/BAND_AGENT_RED_KEY"})
            return False, checks
        rest_client = RestClient(api_key=api_key)

    band_msgs = _fetch_all_band_messages(rest_client, room_id)

    for t in tickets:
        tid = t.get("ticket_id", "unknown")
        rep_id = t.get("band_report_msg_id")
        rep_ts = t.get("band_report_created_at")
        rep_text = t.get("full_report_text", "")

        if not rep_id or rep_id not in band_msgs:
            checks.append({
                "check": f"band_report:{tid}",
                "status": "FAIL",
                "detail": f"Report msg_id={rep_id!r} not found in BAND room {room_id}",
            })
            continue

        b_msg = band_msgs[rep_id]
        text_match = (b_msg["content"] == rep_text)
        ts_match = (b_msg["created_at"] == str(rep_ts))
        if text_match and ts_match:
            checks.append({
                "check": f"band_report:{tid}",
                "status": "PASS",
                "detail": f"msg_id={rep_id} ts={rep_ts} text_match=True",
            })
        else:
            checks.append({
                "check": f"band_report:{tid}",
                "status": "FAIL",
                "detail": f"msg_id={rep_id} text_match={text_match} ts_match={ts_match}",
            })

    all_passed = all(c["status"] == "PASS" for c in checks)
    return all_passed, checks


def format_table(checks: list[dict[str, str]]) -> str:
    lines = [
        "| Check | Status | Detail |",
        "|---|---|---|",
    ]
    for c in checks:
        detail = c["detail"].replace("|", "\\|")
        lines.append(f"| `{c['check']}` | **{c['status']}** | {detail} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Verify Trust Fall result provenance against BAND and git")
    parser.add_argument("result_json", help="Path to result JSON file")
    parser.add_argument("--allow-loopback", action="store_true", help="Allow loopback/fake sandbox for C1 comparison run")
    args = parser.parse_args()

    ok, checks = verify_provenance(Path(args.result_json), allow_loopback=args.allow_loopback)
    print(format_table(checks))
    passed_n = sum(1 for c in checks if c["status"] == "PASS")
    print(f"\nProvenance Verification: {'PASS' if ok else 'FAIL'} ({passed_n}/{len(checks)} checks passed)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
