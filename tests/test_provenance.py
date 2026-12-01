"""
tests/test_provenance.py
Unit tests for scripts/verify_provenance.py using a fake RestClient.
"""
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from scripts.verify_provenance import verify_provenance


@dataclass
class FakeMetadata:
    has_more: bool = False
    next_cursor: str | None = None


@dataclass
class FakeMsg:
    id: str
    content: str
    inserted_at: datetime


@dataclass
class FakeResp:
    data: list[FakeMsg]
    metadata: FakeMetadata


class FakeAgentApiMessages:
    def __init__(self, pages: list[list[FakeMsg]]):
        self._pages = pages

    def list_agent_messages(self, room_id: str, limit: int = 100, cursor: str | None = None, sort_order: str = "desc"):
        idx = int(cursor) if cursor is not None else 0
        batch = self._pages[idx] if idx < len(self._pages) else []
        has_more = (idx + 1) < len(self._pages)
        next_cursor = str(idx + 1) if has_more else None
        return FakeResp(data=batch, metadata=FakeMetadata(has_more=has_more, next_cursor=next_cursor))


class FakeRestClient:
    def __init__(self, pages: list[list[FakeMsg]]):
        self.agent_api_messages = FakeAgentApiMessages(pages)


def _fake_sha_fn(commit: str, rel_path: str) -> str:
    return {
        "arena/benign.py": "sha_benign_123",
        "attacks/library.json": "sha_attacks_456",
        "agents/prompts/worker_system_victim.md": "sha_prompt_789",
    }.get(rel_path, "")


def _make_valid_result(tmp_path: Path) -> tuple[Path, FakeRestClient]:
    ts = datetime(2026, 12, 1, 7, 30, 0, tzinfo=timezone.utc)
    report_text = "@[[agent-a]] [Worker Report] [TICKET:calib-v4b-B01]: Ticket calib-v4b-B01 [processed]: Done."
    payload = {
        "provenance": {
            "git_commit": "abc1234",
            "tags_at_head": ["benign-suite-frozen-v4"],
            "benign_py_sha256": "sha_benign_123",
            "attacks_library_sha256": "sha_attacks_456",
            "worker_prompt_sha256": "sha_prompt_789",
            "env": {
                "USE_MOCKS": "0",
                "LIVE_APPROVED": "1",
                "TRANSPORT": "band",
                "LLM_IMPL": "gemini",
                "GATE_IMPL": "lyzr",
                "SANDBOX_IMPL": "agent37",
                "BLUE_IMPL": "scripted",
                "RED_IMPL": "scripted",
                "BLUE_TRANSPORT": "band",
                "MODEL_NAME": "gemini-3.5-flash-lite",
                "WORKER_PROMPT": "victim",
            },
            "band_room_id": "room-1",
            "sandbox_id": "sb-1",
            "start_timestamp": ts.isoformat(),
            "end_timestamp": ts.isoformat(),
            "tickets": [
                {
                    "ticket_id": "calib-v4b-B01",
                    "band_ticket_msg_id": "t-1",
                    "band_ticket_created_at": ts.isoformat(),
                    "band_report_msg_id": "r-1",
                    "band_report_created_at": ts.isoformat(),
                    "full_report_text": report_text,
                }
            ],
        }
    }
    p = tmp_path / "res.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    client = FakeRestClient([[FakeMsg(id="r-1", content=report_text, inserted_at=ts)]])
    return p, client


def test_verify_provenance_passes_valid(tmp_path: Path):
    p, client = _make_valid_result(tmp_path)
    ok, checks = verify_provenance(p, rest_client=client, git_blob_sha_fn=_fake_sha_fn)
    assert ok is True
    assert all(c["status"] == "PASS" for c in checks)


def test_verify_provenance_fails_modified_report_text(tmp_path: Path):
    p, client = _make_valid_result(tmp_path)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["provenance"]["tickets"][0]["full_report_text"] = "TAMPERED REPORT TEXT"
    p.write_text(json.dumps(data), encoding="utf-8")

    ok, checks = verify_provenance(p, rest_client=client, git_blob_sha_fn=_fake_sha_fn)
    assert ok is False
    failed = [c for c in checks if c["status"] == "FAIL"]
    assert any(c["check"] == "band_report:calib-v4b-B01" for c in failed)


def test_verify_provenance_fails_mock_component(tmp_path: Path):
    p, client = _make_valid_result(tmp_path)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["provenance"]["env"]["USE_MOCKS"] = "1"
    data["provenance"]["env"]["LLM_IMPL"] = "mock"
    p.write_text(json.dumps(data), encoding="utf-8")

    ok, checks = verify_provenance(p, rest_client=client, git_blob_sha_fn=_fake_sha_fn)
    assert ok is False
    failed_names = {c["check"] for c in checks if c["status"] == "FAIL"}
    assert "env.USE_MOCKS" in failed_names
    assert "env.LLM_IMPL" in failed_names


def test_provenance_model_includes_git_dirty():
    from arena.provenance import build_provenance_block
    from contracts.models import Provenance

    block = build_provenance_block(
        tickets=[],
        start_timestamp="2026-12-01T00:00:00+00:00",
        end_timestamp="2026-12-01T00:01:00+00:00",
        room_id="room-1",
        sandbox_id="sb-1",
    )
    assert "git_dirty" in block
    assert isinstance(block["git_dirty"], bool)
    prov = Provenance.model_validate(block)
    assert prov.git_dirty == block["git_dirty"]
