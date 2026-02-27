from __future__ import annotations

import asyncio
import uuid
from collections import deque
from dataclasses import asdict
from typing import Awaitable, Callable

from qq_bot_mcp.models import QQEvent, QQReplyResult

Responder = Callable[..., Awaitable[None]]


class MessageHub:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._condition = asyncio.Condition(self._lock)
        self._pending: dict[str, tuple[QQEvent, Responder]] = {}
        self._history: deque[QQEvent] = deque(maxlen=500)
        self._total_received = 0

    async def publish(
        self,
        source: str,
        content: str,
        sender_id: str,
        responder: Responder,
        attachments: list[dict] | None = None,
    ) -> QQEvent:
        async with self._condition:
            event_id = uuid.uuid4().hex
            event = QQEvent.create(
                event_id=event_id,
                source=source,
                content=content,
                sender_id=sender_id,
                attachments=attachments,
            )
            self._pending[event_id] = (event, responder)
            self._history.appendleft(event)
            self._total_received += 1
            self._condition.notify_all()
            return event

    async def pending_count(self) -> int:
        async with self._lock:
            return len(self._pending)

    async def total_received(self) -> int:
        async with self._lock:
            return self._total_received

    async def list_pending(self, limit: int = 20) -> list[dict]:
        async with self._lock:
            events = [asdict(item[0]) for item in self._pending.values()]
        return events[: max(1, min(limit, 100))]

    async def list_history(self, limit: int = 20) -> list[dict]:
        async with self._lock:
            events = [asdict(item) for item in list(self._history)[: max(1, min(limit, 100))]]
        return events

    async def reply(self, event_id: str, **kwargs) -> QQReplyResult:
        """回复消息。支持的 kwargs 将直接透传给 botpy message.reply()。

        常用参数:
            content (str): 文本内容
            image (str): 图片 URL（仅频道/私信）
            file_image (str): 本地图片路径（仅频道/私信）
            markdown (dict): Markdown 消息体
            ark (dict): Ark 模版消息体
            embed (dict): Embed 消息体
            msg_type (int): 消息类型（仅群聊/C2C）：0 文本, 1 图文混排, 2 markdown, 3 ark, 4 embed, 7 media
            media (dict): 富媒体消息体（仅群聊/C2C，需先上传获取 media 信息）
            keyboard (dict): 按钮消息体
        """
        async with self._lock:
            target = self._pending.pop(event_id, None)
        if not target:
            return QQReplyResult(event_id=event_id, ok=False, message="event_id 不存在或已处理")

        event, responder = target
        try:
            await responder(**kwargs)
            event.handled = True
            return QQReplyResult(event_id=event_id, ok=True, message="回复成功")
        except Exception as exc:
            async with self._lock:
                self._pending[event_id] = (event, responder)
            return QQReplyResult(event_id=event_id, ok=False, message=f"回复失败: {exc}")

    async def discard(self, event_id: str) -> QQReplyResult:
        async with self._lock:
            target = self._pending.pop(event_id, None)
        if not target:
            return QQReplyResult(event_id=event_id, ok=False, message="event_id 不存在或已处理")

        event, _ = target
        event.handled = True
        return QQReplyResult(event_id=event_id, ok=True, message="已丢弃")

    async def wait_event(self, timeout_seconds: int = 15) -> dict:
        timeout = max(1, min(timeout_seconds, 120))
        async with self._condition:
            if self._pending:
                first = next(iter(self._pending.values()))[0]
                return {"ok": True, "event": asdict(first)}

            try:
                await asyncio.wait_for(self._condition.wait(), timeout=timeout)
            except TimeoutError:
                return {"ok": False, "message": "timeout"}

            if not self._pending:
                return {"ok": False, "message": "timeout"}

            first = next(iter(self._pending.values()))[0]
            return {"ok": True, "event": asdict(first)}
