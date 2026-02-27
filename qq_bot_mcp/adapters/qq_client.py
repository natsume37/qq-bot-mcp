from __future__ import annotations

import asyncio
import re
from typing import Any

import botpy
from botpy.message import C2CMessage, DirectMessage, GroupMessage, Message

from qq_bot_mcp.config import RuntimeConfig
from qq_bot_mcp.services.message_hub import MessageHub


def clean_text(text: str) -> str:
    cleaned = re.sub(r"<@!?.*?>", "", text or "")
    return cleaned.strip()


def _extract_attachments(message: Message | DirectMessage | C2CMessage | GroupMessage) -> list[dict]:
    """从消息中提取附件信息（图片、视频、文件等）。"""
    raw = getattr(message, "attachments", None) or []
    result: list[dict] = []
    for att in raw:
        result.append({
            "content_type": getattr(att, "content_type", "") or "",
            "filename": getattr(att, "filename", "") or "",
            "url": getattr(att, "url", "") or "",
            "width": getattr(att, "width", None),
            "height": getattr(att, "height", None),
            "size": getattr(att, "size", None),
        })
    return result


class QQMCPClient(botpy.Client):
    def __init__(self, config: RuntimeConfig, hub: MessageHub, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.config = config
        self.hub = hub
        self._c2c_msg_seq = 1

    def _next_c2c_msg_seq(self) -> int:
        self._c2c_msg_seq += 1
        if self._c2c_msg_seq > 1000000:
            self._c2c_msg_seq = 1
        return self._c2c_msg_seq

    async def on_ready(self):
        print("QQ Bot runtime started")

    def _get_sender_id(self, message: Message | DirectMessage | C2CMessage | GroupMessage) -> str:
        for attr in ("author", "src_guild_id", "group_openid", "openid"):
            value = getattr(message, attr, None)
            if value and hasattr(value, "id"):
                return str(getattr(value, "id"))
            if value and hasattr(value, "member_openid"):
                return str(getattr(value, "member_openid"))
            if value and hasattr(value, "user_openid"):
                return str(getattr(value, "user_openid"))
            if value and isinstance(value, str):
                return value
        return "unknown"

    def _make_responder(self, message: Message | DirectMessage | C2CMessage | GroupMessage):
        """构建通用回复函数，支持 **kwargs 透传给 botpy message.reply()。"""

        async def _async_reply(**kwargs: Any) -> None:
            if isinstance(message, (C2CMessage, GroupMessage)):
                kwargs.setdefault("msg_seq", self._next_c2c_msg_seq())
            await message.reply(**kwargs)

        return _async_reply

    async def _handle_message(
        self,
        message: Message | DirectMessage | C2CMessage | GroupMessage,
        source: str,
    ) -> None:
        text = clean_text(getattr(message, "content", "") or "")
        attachments = _extract_attachments(message)

        # 既无文本也无附件则忽略
        if not text and not attachments:
            return

        await self.hub.publish(
            source=source,
            content=text,
            sender_id=self._get_sender_id(message),
            responder=self._make_responder(message),
            attachments=attachments,
        )

    async def on_at_message_create(self, message: Message):
        await self._handle_message(message, source="guild_at")

    async def on_direct_message_create(self, message: DirectMessage):
        await self._handle_message(message, source="direct_message")

    async def on_c2c_message_create(self, message: C2CMessage):
        await self._handle_message(message, source="c2c")

    async def on_group_at_message_create(self, message: GroupMessage):
        await self._handle_message(message, source="group_at")
