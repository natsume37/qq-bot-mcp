from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(slots=True)
class QQBotConfig:
    appid: str = ""
    secret: str = ""


@dataclass(slots=True)
class RuntimeConfig:
    qq: QQBotConfig


def load_runtime_config(env_file: str | None = None, require_qq: bool = True) -> RuntimeConfig:
    env_path = Path(env_file).resolve() if env_file else Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(dotenv_path=env_path, override=True)

    appid = (os.getenv("qq_bot_id") or "").strip()
    secret = (os.getenv("qq_bot_appsecret") or "").strip()
    if require_qq and (not appid or not secret):
        raise RuntimeError("缺少环境变量 qq_bot_id 或 qq_bot_appsecret")

    return RuntimeConfig(
        qq=QQBotConfig(appid=appid, secret=secret),
    )
