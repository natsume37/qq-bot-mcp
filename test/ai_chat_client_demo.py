from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any
from urllib import error, request

from dotenv import load_dotenv
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parent.parent


def load_env(env_file: str | None = None) -> None:
    env_path = Path(env_file).resolve() if env_file else ROOT / ".env"
    load_dotenv(dotenv_path=env_path, override=True)


class DeepSeekClient:
    def __init__(self, api_key: str, model: str, base_url: str, timeout: float = 30.0):
        self.api_key = api_key.strip()
        self.model = model.strip() or "deepseek-chat"
        self.base_url = base_url.rstrip("/") or "https://api.deepseek.com/v1"
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def reply(self, user_text: str) -> str:
        payload = {
            "model": self.model,
            "temperature": 0.7,
            "messages": [
                {"role": "system", "content": "你是一个简洁友好的QQ助手，请用中文回复。"},
                {"role": "user", "content": user_text},
            ],
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        def _request() -> str:
            req = request.Request(
                url=f"{self.base_url}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="ignore")
                raise RuntimeError(f"DeepSeek HTTP {exc.code}: {body}") from exc

            text = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            return text or "我现在有点忙，稍后再试试～"

        return await asyncio.to_thread(_request)


def extract_result(result: Any) -> Any:
    if getattr(result, "structuredContent", None) is not None:
        return result.structuredContent

    content_blocks = getattr(result, "content", None) or []
    text_parts: list[str] = []
    for block in content_blocks:
        text = getattr(block, "text", None)
        if text:
            text_parts.append(text)

    if not text_parts:
        return {"ok": False, "message": "empty result"}

    joined = "\n".join(text_parts)
    try:
        return json.loads(joined)
    except json.JSONDecodeError:
        return {"text": joined}


async def call_tool(session: ClientSession, name: str, arguments: dict[str, Any] | None = None) -> Any:
    result = await session.call_tool(name=name, arguments=arguments or {})
    return extract_result(result)


async def run_demo(timeout_seconds: int = 30, env_file: str | None = None) -> None:
    load_env(env_file=env_file)

    client = DeepSeekClient(
        api_key=os.getenv("LLM_API_KEY", ""),
        model=os.getenv("LLM_MODEL", "deepseek-chat"),
        base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        timeout=float(os.getenv("LLM_TIMEOUT", "30")),
    )

    if not client.enabled:
        raise RuntimeError("缺少 LLM_API_KEY，请先在 .env 配置 DeepSeek API Key")

    server = StdioServerParameters(
        command="uv",
        args=["run", "qq-bot-mcp", "--mode", "all"],
    )

    async with stdio_client(server) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            status = await call_tool(session, "qqbot_status")
            print("MCP connected:", status)
            print("AI demo 已启动，等待 QQ 消息（Ctrl+C 退出）...")

            while True:
                result = await call_tool(session, "qqbot_wait_event", {"timeout_seconds": timeout_seconds})
                if not isinstance(result, dict) or not result.get("ok"):
                    await asyncio.sleep(0.2)
                    continue

                event = result.get("event")
                if not isinstance(event, dict):
                    continue

                event_id = str(event.get("event_id", ""))
                content = str(event.get("content", "")).strip()
                attachments = event.get("attachments", [])

                if not event_id:
                    continue

                if not content and not attachments:
                    await call_tool(session, "qqbot_discard_event", {"event_id": event_id})
                    continue

                user_text = content or ""
                if attachments:
                    attach_desc = "\n".join(
                        f"附件: {item.get('filename', 'unknown')} {item.get('url', '')}"
                        for item in attachments
                    )
                    user_text = f"{user_text}\n{attach_desc}".strip()

                try:
                    reply = await client.reply(user_text)
                except Exception as exc:
                    reply = f"抱歉，AI暂时不可用：{exc}"

                await call_tool(
                    session,
                    "qqbot_reply_event",
                    {"event_id": event_id, "content": reply[:1800]},
                )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DeepSeek MCP client demo")
    parser.add_argument("--env-file", default=None, help=".env 文件路径")
    parser.add_argument("--timeout-seconds", type=int, default=30, help="等待 QQ 事件超时时间")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        asyncio.run(run_demo(timeout_seconds=max(1, args.timeout_seconds), env_file=args.env_file))
    except KeyboardInterrupt:
        print("\n已退出 AI demo")


if __name__ == "__main__":
    main()
