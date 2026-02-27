from __future__ import annotations

import argparse
import asyncio
import sys

from qq_bot_mcp.mcp.server import build_mcp_server
from qq_bot_mcp.runtime import create_runtime


def _safe_notice(message: str) -> None:
    try:
        print(message)
    except Exception:
        try:
            sys.__stderr__.write(f"{message}\n")
            sys.__stderr__.flush()
        except Exception:
            pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="qq_bot_MCP runtime")
    parser.add_argument("--env-file", default=None, help=".env 文件路径")
    parser.add_argument(
        "--mode",
        choices=["all", "bot", "mcp"],
        default="all",
        help="all: 启动QQ Bot与MCP；bot: 仅启动QQ Bot；mcp: 仅启动MCP",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    runtime = create_runtime(env_file=args.env_file, require_qq=args.mode in {"all", "bot"})

    if args.mode == "bot":
        print("QQ Bot 协程运行中，按 Ctrl+C 退出")
        try:
            asyncio.run(runtime.run_forever())
        except KeyboardInterrupt:
            _safe_notice("\n收到 Ctrl+C，正在安全关闭 QQ Bot...")
            asyncio.run(runtime.stop(timeout_seconds=5.0))
        return

    app = build_mcp_server(runtime, start_bot_on_server_start=args.mode == "all")
    try:
        app.run()
    except KeyboardInterrupt:
        _safe_notice("\n收到 Ctrl+C，正在安全关闭 MCP Server...")
        if runtime.is_running:
            asyncio.run(runtime.stop(timeout_seconds=5.0))


if __name__ == "__main__":
    main()
