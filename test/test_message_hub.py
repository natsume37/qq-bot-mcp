"""MessageHub 单元测试。"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qq_bot_mcp.services.message_hub import MessageHub


@pytest.fixture
def hub() -> MessageHub:
    return MessageHub()


async def _noop_responder(**kwargs):
    """空回复函数，用于测试。"""
    pass


async def _error_responder(**kwargs):
    """模拟回复失败。"""
    raise RuntimeError("模拟发送失败")


@pytest.mark.asyncio
async def test_publish_and_pending(hub: MessageHub):
    event = await hub.publish(
        source="test",
        content="hello",
        sender_id="user1",
        responder=_noop_responder,
    )
    assert event.event_id
    assert event.content == "hello"
    assert await hub.pending_count() == 1
    assert await hub.total_received() == 1


@pytest.mark.asyncio
async def test_list_pending(hub: MessageHub):
    await hub.publish(source="test", content="msg1", sender_id="u1", responder=_noop_responder)
    await hub.publish(source="test", content="msg2", sender_id="u2", responder=_noop_responder)

    pending = await hub.list_pending(limit=10)
    assert len(pending) == 2
    assert pending[0]["content"] == "msg1"
    assert pending[1]["content"] == "msg2"


@pytest.mark.asyncio
async def test_list_history(hub: MessageHub):
    await hub.publish(source="test", content="a", sender_id="u1", responder=_noop_responder)
    await hub.publish(source="test", content="b", sender_id="u2", responder=_noop_responder)

    history = await hub.list_history(limit=5)
    assert len(history) == 2
    # history 按最新在前
    assert history[0]["content"] == "b"
    assert history[1]["content"] == "a"


@pytest.mark.asyncio
async def test_reply_success(hub: MessageHub):
    event = await hub.publish(source="test", content="hi", sender_id="u1", responder=_noop_responder)

    result = await hub.reply(event_id=event.event_id, content="reply")
    assert result.ok is True
    assert await hub.pending_count() == 0


@pytest.mark.asyncio
async def test_reply_not_found(hub: MessageHub):
    result = await hub.reply(event_id="nonexistent", content="reply")
    assert result.ok is False


@pytest.mark.asyncio
async def test_reply_failure_restores_pending(hub: MessageHub):
    event = await hub.publish(source="test", content="hi", sender_id="u1", responder=_error_responder)

    result = await hub.reply(event_id=event.event_id, content="reply")
    assert result.ok is False
    assert "模拟发送失败" in result.message
    # 失败后事件应恢复到 pending
    assert await hub.pending_count() == 1


@pytest.mark.asyncio
async def test_discard(hub: MessageHub):
    event = await hub.publish(source="test", content="discard me", sender_id="u1", responder=_noop_responder)

    result = await hub.discard(event_id=event.event_id)
    assert result.ok is True
    assert await hub.pending_count() == 0


@pytest.mark.asyncio
async def test_discard_not_found(hub: MessageHub):
    result = await hub.discard(event_id="nonexistent")
    assert result.ok is False


@pytest.mark.asyncio
async def test_wait_event_immediate(hub: MessageHub):
    await hub.publish(source="test", content="waiting", sender_id="u1", responder=_noop_responder)

    result = await hub.wait_event(timeout_seconds=1)
    assert result["ok"] is True
    assert result["event"]["content"] == "waiting"


@pytest.mark.asyncio
async def test_wait_event_timeout(hub: MessageHub):
    result = await hub.wait_event(timeout_seconds=1)
    assert result["ok"] is False


@pytest.mark.asyncio
async def test_wait_event_notify(hub: MessageHub):
    """测试 wait_event 在新消息到达时被唤醒。"""
    async def _publish_later():
        await asyncio.sleep(0.1)
        await hub.publish(source="test", content="delayed", sender_id="u1", responder=_noop_responder)

    task = asyncio.create_task(_publish_later())
    result = await hub.wait_event(timeout_seconds=5)
    await task

    assert result["ok"] is True
    assert result["event"]["content"] == "delayed"


@pytest.mark.asyncio
async def test_attachments(hub: MessageHub):
    attachments = [{"content_type": "image/png", "filename": "test.png", "url": "https://example.com/test.png"}]
    event = await hub.publish(
        source="test",
        content="see image",
        sender_id="u1",
        responder=_noop_responder,
        attachments=attachments,
    )
    assert event.attachments == attachments

    pending = await hub.list_pending()
    assert pending[0]["attachments"] == attachments
