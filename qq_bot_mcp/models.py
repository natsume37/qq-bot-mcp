from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class Attachment:
    """消息中的附件（图片、视频、文件等）。"""
    content_type: str = ""
    filename: str = ""
    url: str = ""
    width: int | None = None
    height: int | None = None
    size: int | None = None


@dataclass(slots=True)
class QQEvent:
    event_id: str
    source: str
    content: str
    sender_id: str
    created_at: str
    attachments: list[dict] = field(default_factory=list)
    handled: bool = False

    @classmethod
    def create(
        cls,
        event_id: str,
        source: str,
        content: str,
        sender_id: str,
        attachments: list[dict] | None = None,
    ) -> "QQEvent":
        return cls(
            event_id=event_id,
            source=source,
            content=content,
            sender_id=sender_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            attachments=attachments or [],
        )


@dataclass(slots=True)
class QQReplyResult:
    event_id: str
    ok: bool
    message: str
    data: Any | None = None
