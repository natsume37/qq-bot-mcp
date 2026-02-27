from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import asdict

from mcp.server.fastmcp import FastMCP

from qq_bot_mcp.models import QQReplyResult
from qq_bot_mcp.runtime import QQBotRuntime


def build_mcp_server(runtime: QQBotRuntime, start_bot_on_server_start: bool = True) -> FastMCP:
    @asynccontextmanager
    async def _lifespan(_: FastMCP):
        if start_bot_on_server_start:
            await runtime.start()
        try:
            yield
        finally:
            if start_bot_on_server_start:
                await runtime.stop()

    app = FastMCP("qq_bot_MCP", lifespan=_lifespan)

    @app.tool(name="qqbot_status", description="获取 QQ Bot 当前运行状态，包括是否在线、待处理消息数、总接收消息数")
    async def qqbot_status() -> dict:
        return await runtime.status()

    @app.tool(name="qqbot_list_pending", description="列出当前待处理的消息事件（尚未回复或丢弃的消息）")
    async def qqbot_list_pending(limit: int = 20) -> list[dict]:
        return await runtime.hub.list_pending(limit=limit)

    @app.tool(name="qqbot_list_history", description="列出最近收到的历史消息记录")
    async def qqbot_list_history(limit: int = 20) -> list[dict]:
        return await runtime.hub.list_history(limit=limit)

    @app.tool(
        name="qqbot_reply_event",
        description="回复指定的消息事件。支持纯文本、图片URL、Markdown、Ark、Embed 等消息类型。"
        "频道/私信场景直接传 content/image 等参数；"
        "群聊/C2C 场景需设置 msg_type（0文本 1图文 2markdown 3ark 4embed 7media）",
    )
    async def qqbot_reply_event(
        event_id: str,
        content: str | None = None,
        msg_type: int | None = None,
        image: str | None = None,
        markdown: dict | None = None,
        ark: dict | None = None,
        embed: dict | None = None,
        media: dict | None = None,
        keyboard: dict | None = None,
    ) -> dict:
        kwargs: dict = {}
        if content is not None:
            kwargs["content"] = content
        if msg_type is not None:
            kwargs["msg_type"] = msg_type
        if image is not None:
            kwargs["image"] = image
        if markdown is not None:
            kwargs["markdown"] = markdown
        if ark is not None:
            kwargs["ark"] = ark
        if embed is not None:
            kwargs["embed"] = embed
        if media is not None:
            kwargs["media"] = media
        if keyboard is not None:
            kwargs["keyboard"] = keyboard
        if not kwargs:
            return asdict(QQReplyResult(event_id=event_id, ok=False, message="至少需要提供一个回复参数"))
        result = await runtime.hub.reply(event_id=event_id, **kwargs)
        return asdict(result)

    @app.tool(name="qqbot_discard_event", description="丢弃指定的消息事件，不做任何回复")
    async def qqbot_discard_event(event_id: str) -> dict:
        result = await runtime.hub.discard(event_id=event_id)
        return asdict(result)

    @app.tool(name="qqbot_wait_event", description="阻塞等待新的消息事件到达，超时后返回空结果。事件中包含 content（文本）和 attachments（附件列表）")
    async def qqbot_wait_event(timeout_seconds: int = 15) -> dict:
        return await runtime.hub.wait_event(timeout_seconds=timeout_seconds)

    @app.tool(
        name="qqbot_capabilities",
        description="查询 QQ Bot 支持的消息类型、场景、交互方式及平台限制说明",
    )
    def qqbot_capabilities() -> dict:
        return {
            "supported_scenes": ["group", "guild", "direct_message", "c2c"],
            "interaction_modes": ["at_message", "direct_message", "c2c_message", "group_at_message"],
            "message_types": {
                "text": "纯文本消息（content 参数）",
                "image": "图片消息（image=URL 或通过 media 发送）",
                "markdown": "Markdown 消息（markdown 参数，需申请权限）",
                "ark": "Ark 模版消息（ark 参数）",
                "embed": "Embed 消息（embed 参数）",
                "media": "富媒体消息（需先调用上传接口获取 media 信息，仅群聊/C2C）",
                "keyboard": "按钮消息（keyboard 参数，可与 markdown 配合）",
            },
            "msg_type_codes": {
                "0": "文本",
                "1": "图文混排",
                "2": "Markdown",
                "3": "Ark",
                "4": "Embed",
                "7": "Media 富媒体",
            },
            "notes": {
                "guild_image": "频道/私信场景可直接传 image=URL 发送图片",
                "group_c2c_media": "群聊/C2C 发送图片需先上传获取 media 信息，再设置 msg_type=7",
                "active_push_limit": "主动消息有配额限制，需结合具体应用与审核规则使用",
                "markdown_permission": "Markdown 消息需要先在开放平台申请权限",
            },
        }

    return app
