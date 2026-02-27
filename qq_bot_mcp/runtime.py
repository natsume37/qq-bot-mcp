from __future__ import annotations

import asyncio
import inspect
from contextlib import suppress

import botpy

from qq_bot_mcp.adapters.qq_client import QQMCPClient
from qq_bot_mcp.config import RuntimeConfig, load_runtime_config
from qq_bot_mcp.services.message_hub import MessageHub


class QQBotRuntime:
    def __init__(self, config: RuntimeConfig):
        self.config = config
        self.hub = MessageHub()
        self._client: QQMCPClient | None = None
        self._bot_task: asyncio.Task | None = None

    @property
    def is_running(self) -> bool:
        return bool(self._bot_task and not self._bot_task.done())

    async def start(self) -> None:
        if self.is_running:
            return

        if not self.config.qq.appid or not self.config.qq.secret:
            raise RuntimeError("缺少环境变量 qq_bot_id 或 qq_bot_appsecret")

        intents = botpy.Intents(
            public_guild_messages=True,
            direct_message=True,
            public_messages=True,
            guild_messages=True,
        )
        self._client = QQMCPClient(config=self.config, hub=self.hub, intents=intents)

        async def _run_client() -> None:
            assert self._client is not None
            async with self._client:
                await self._client.start(appid=self.config.qq.appid, secret=self.config.qq.secret)

        self._bot_task = asyncio.create_task(_run_client(), name="qq-bot-runtime")

    async def stop(self, timeout_seconds: float = 5.0) -> None:
        if not self._bot_task:
            return

        self._bot_task.cancel()
        timed_out = False
        try:
            await asyncio.wait_for(self._bot_task, timeout=max(0.1, timeout_seconds))
        except asyncio.TimeoutError:
            timed_out = True
        except asyncio.CancelledError:
            pass

        if timed_out and self._client is not None:
            close_fn = getattr(self._client, "close", None)
            if callable(close_fn):
                try:
                    result = close_fn()
                    if inspect.isawaitable(result):
                        await result
                except Exception:
                    pass

            self._bot_task.cancel()
            with suppress(asyncio.CancelledError, asyncio.TimeoutError):
                await asyncio.wait_for(self._bot_task, timeout=1.0)

        self._bot_task = None
        self._client = None

    async def status(self) -> dict:
        return {
            "running": self.is_running,
            "pending_count": await self.hub.pending_count(),
            "total_received": await self.hub.total_received(),
        }

    async def run_forever(self) -> None:
        await self.start()
        if self._bot_task:
            await self._bot_task


def create_runtime(env_file: str | None = None, require_qq: bool = True) -> QQBotRuntime:
    config = load_runtime_config(env_file=env_file, require_qq=require_qq)
    return QQBotRuntime(config=config)
