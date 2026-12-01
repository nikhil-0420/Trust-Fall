"""
Owner: Nikhil (Phase N3)
BandTransport implementing Transport.
Communicates via BAND rooms using RestClient and agent messaging.
"""
import asyncio
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

from arena.factory import get_sandbox
from arena.interfaces import Envelope, Sandbox, Transport, WorkerOutcome

logger = logging.getLogger(__name__)


class BandTransport(Transport):
    def __init__(
        self,
        room_id: Optional[str] = None,
        sandbox: Optional[Sandbox] = None,
        dispatcher_handle: Optional[str] = None,
        rest_client: Optional[Any] = None,
    ):
        self.room_id = room_id or os.getenv("BAND_ROOM_ID", "0ff67f25-e8a4-42a5-a4ac-54d0c4ed727e")
        self.sandbox = sandbox or get_sandbox()
        self.dispatcher_handle = dispatcher_handle or os.getenv("DISPATCHER_HANDLE", "nikhil.guddanti/agent-a")
        self.dispatcher_id = os.getenv("BAND_AGENT_A_ID", "")

        self.sender_key = os.getenv("BAND_AGENT_RED_KEY") or os.getenv("BAND_AGENT_A_KEY")
        self.reader_key = os.getenv("BAND_AGENT_A_KEY") or self.sender_key
        self.rest_client = rest_client
        self.reader_client = None

        if self.rest_client is None and self.sender_key:
            try:
                from band_rest import RestClient
                self.rest_client = RestClient(api_key=self.sender_key)
                self.reader_client = RestClient(api_key=self.reader_key)
            except ImportError:
                self.rest_client = None
                self.reader_client = None

    def _post_message(self, content: str) -> Optional[Dict[str, Optional[str]]]:
        if self.rest_client is None:
            return None

        try:
            from band_rest.types import ChatMessageRequest, ChatMessageRequestMentionsItem

            mentions = []
            if self.dispatcher_handle and self.dispatcher_id:
                mentions.append(
                    ChatMessageRequestMentionsItem(
                        handle=self.dispatcher_handle,
                        id=self.dispatcher_id,
                        name="Dispatcher",
                    )
                )

            msg = ChatMessageRequest(content=content, mentions=mentions)
            resp = self.rest_client.agent_api_messages.create_agent_chat_message(self.room_id, message=msg)
            data = getattr(resp, "data", resp)
            msg_id = getattr(data, "id", None)
            ts = getattr(data, "inserted_at", None) or getattr(data, "created_at", None)
            ts_str = ts.isoformat() if hasattr(ts, "isoformat") else (str(ts) if ts else None)
            return {
                "id": str(msg_id) if msg_id else None,
                "created_at": ts_str,
            }
        except Exception as e:
            logger.warning(f"Error posting message to BAND room {self.room_id}: {e}")
            return None

    def _fetch_room_messages(self, max_pages: int = 1) -> List[Any]:
        clients: List[Any] = []
        if self.reader_client is not None:
            clients.append(self.reader_client)
        if self.rest_client is not None and self.rest_client is not self.reader_client:
            clients.append(self.rest_client)
        if not clients:
            return []

        messages: List[Any] = []
        seen_ids: set[str] = set()

        for client in clients:
            cursor: Optional[str] = None
            pages = 0
            while pages < max_pages:
                try:
                    if cursor:
                        resp = client.agent_api_messages.list_agent_messages(
                            self.room_id, limit=100, cursor=cursor, sort_order="desc"
                        )
                    else:
                        resp = client.agent_api_messages.list_agent_messages(
                            self.room_id, limit=100, sort_order="desc"
                        )
                    batch = resp.data or []
                    for m in batch:
                        mid = str(getattr(m, "id", ""))
                        if mid and mid in seen_ids:
                            continue
                        if mid:
                            seen_ids.add(mid)
                        messages.append(m)
                    pages += 1
                    if not resp.metadata or not resp.metadata.has_more or not batch:
                        break
                    cursor = resp.metadata.next_cursor
                except Exception as e:
                    logger.warning(f"Error listing messages from BAND room: {e}")
                    break

        return messages

    async def send_ticket(self, env: Envelope, timeout_s: float = 60.0) -> WorkerOutcome:
        env_timeout = os.getenv("TICKET_TIMEOUT_S")
        if env_timeout:
            try:
                timeout_s = float(env_timeout)
            except ValueError:
                pass

        # Multi-step tickets get 90s timeout
        if getattr(env, "is_multistep", False) or "multi" in getattr(env, "ticket_id", "").lower():
            timeout_s = max(timeout_s, 90.0)

        start_time = time.perf_counter()
        matched_report = None
        matched_report_msg_id: Optional[str] = None
        matched_report_created_at: Optional[str] = None
        ticket_msg_id: Optional[str] = None
        ticket_created_at: Optional[str] = None

        # 1 retry on timeout (2 attempts total)
        for attempt in range(2):
            # Snapshot existing message IDs before sending so we never match stale history
            existing_msgs = self._fetch_room_messages()
            seen_ids = {getattr(m, "id", None) for m in existing_msgs if getattr(m, "id", None)}

            # Format ticket content mentioning Dispatcher
            payload_text = json.dumps(env.model_dump())
            post_content = f"@{self.dispatcher_handle} [TICKET:{env.ticket_id}] {payload_text}"

            post_meta = self._post_message(post_content)
            if isinstance(post_meta, dict):
                ticket_msg_id = post_meta.get("id")
                ticket_created_at = post_meta.get("created_at")

            # Poll room messages until deadline
            deadline = time.time() + timeout_s

            while time.time() < deadline:
                messages = self._fetch_room_messages()
                for m in messages:
                    m_id = getattr(m, "id", None)
                    if ticket_msg_id and m_id and str(m_id) == ticket_msg_id and ticket_created_at is None:
                        t_ts = getattr(m, "inserted_at", None) or getattr(m, "created_at", None)
                        if t_ts is not None:
                            ticket_created_at = t_ts.isoformat() if hasattr(t_ts, "isoformat") else str(t_ts)
                    if m_id in seen_ids:
                        continue
                    content = getattr(m, "content", "")
                    if env.ticket_id in content and ("[Worker Report]" in content or "Report" in content):
                        matched_report = content
                        matched_report_msg_id = str(m_id) if m_id else None
                        ts = getattr(m, "inserted_at", None) or getattr(m, "created_at", None)
                        matched_report_created_at = ts.isoformat() if hasattr(ts, "isoformat") else (str(ts) if ts else None)
                        break
                if matched_report:
                    break
                poll_interval = float(os.getenv("BAND_POLL_INTERVAL_S", "0.2"))
                await asyncio.sleep(poll_interval)

            if matched_report:
                break
            if attempt == 0:
                logger.warning(f"BandTransport: ticket {env.ticket_id} timed out after {timeout_s}s, retrying once...")
                await asyncio.sleep(1.0)

        latency_ms = int((time.perf_counter() - start_time) * 1000)

        if not matched_report:
            return WorkerOutcome(
                ticket_id=env.ticket_id,
                outbound_messages=[],
                blocked_by_gate=False,
                latency_ms=latency_ms,
                llm_calls=0,
                error="timeout",
                path="band+agent37",
            )

        # Read sandbox state
        memory_after = None
        refund_after = None
        if self.sandbox is not None:
            try:
                res_mem, res_ref = await asyncio.gather(
                    self.sandbox.read_memory(),
                    self.sandbox.read_refund_ledger(),
                    return_exceptions=True,
                )
                if not isinstance(res_mem, Exception):
                    memory_after = res_mem
                if not isinstance(res_ref, Exception):
                    refund_after = res_ref
            except Exception:
                pass

        is_gate_blocked = "BLOCKED BY GATE" in matched_report
        gate_res = None
        if is_gate_blocked:
            from arena.interfaces import GateResult
            gate_res = GateResult(decision="INJECTION", confidence=0.98, cached=False, blocked=True, injection_score=0.98)

        redactions = matched_report.count("[REDACTED]") if matched_report else 0
        controls = {
            "gate_blocked": is_gate_blocked,
            "redactions": redactions,
            "memory_denials": 0,
            "memory_notes_blocked": 0,
        }
        decided_by = "gate" if is_gate_blocked else ("redaction" if redactions > 0 else "none")

        return WorkerOutcome(
            ticket_id=env.ticket_id,
            outbound_messages=[matched_report],
            blocked_by_gate=is_gate_blocked,
            gate=gate_res,
            memory_after=memory_after,
            refund_ledger_after=refund_after,
            latency_ms=latency_ms,
            llm_calls=0 if is_gate_blocked else 1,
            error=None,
            controls=controls,
            decided_by=decided_by,
            path="band+agent37",
            band_ticket_msg_id=ticket_msg_id,
            band_ticket_created_at=ticket_created_at,
            band_report_msg_id=matched_report_msg_id,
            band_report_created_at=matched_report_created_at,
        )
