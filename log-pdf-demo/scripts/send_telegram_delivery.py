#!/usr/bin/env python3
from __future__ import annotations

"""Send generated delivery files to Telegram using local OpenClaw config.

This is not part of the core analysis pipeline. It is a convenience script used
after artifacts already exist and need to be delivered outward.
"""

import argparse
import json
from pathlib import Path

import requests


def parse_env(paths: list[Path]) -> dict[str, str]:
    """Read simple KEY=VALUE pairs from one or more `.env`-style files."""
    values: dict[str, str] = {}
    for path in paths:
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            line = raw.strip()
            if line.startswith("export "):
                line = line[7:].strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("\"").strip("'")
    return values


def load_telegram_config(config_dir: Path) -> tuple[str, str, str | None]:
    """Merge OpenClaw JSON config and env overrides into one Telegram config."""
    openclaw_json = config_dir / "openclaw.json"
    data = json.loads(openclaw_json.read_text(encoding="utf-8"))
    telegram = data.get("channels", {}).get("telegram", {})
    env = parse_env([config_dir / ".env", config_dir / "env"])

    token = telegram.get("botToken") or env.get("TELEGRAM_BOT_TOKEN")
    chat_id = env.get("OPENCLAW_TELEGRAM_USERID") or env.get("TELEGRAM_CHAT_ID") or telegram.get("chatId") or telegram.get("defaultChatId")
    proxy = telegram.get("proxy")
    if not token or not chat_id:
        raise SystemExit("telegram config is missing bot token or target chat id")
    return token, chat_id, proxy


def get_recent_chat_ids(token: str, proxy: str | None) -> list[str]:
    """Fetch recent chat IDs as a fallback delivery target list."""
    proxies = {"http": proxy, "https": proxy} if proxy else None
    response = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", proxies=proxies, timeout=60)
    payload = response.json()
    chat_ids: list[str] = []
    for item in payload.get("result", []):
        message = item.get("message") or item.get("edited_message") or item.get("channel_post") or {}
        chat = message.get("chat") or {}
        if "id" not in chat:
            continue
        chat_id = str(chat["id"])
        if chat_id not in chat_ids:
            chat_ids.append(chat_id)
    return list(reversed(chat_ids))


def send_document(token: str, chat_id: str, proxy: str | None, file_path: Path, caption: str) -> bool:
    """Upload one file to a target chat and print the Telegram API response."""
    proxies = {"http": proxy, "https": proxy} if proxy else None
    with file_path.open("rb") as handle:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendDocument",
            data={"chat_id": chat_id, "caption": caption},
            files={"document": (file_path.name, handle)},
            proxies=proxies,
            timeout=120,
        )
    try:
        payload = response.json()
        ok = bool(payload.get("ok"))
        detail = payload.get("description", "")
    except Exception:
        ok = False
        detail = response.text[:120]
    print(f"{file_path.name}: status={response.status_code}, ok={ok}, detail={detail}")
    return ok


def main() -> int:
    """CLI entrypoint for sending one or more files with matching captions."""
    parser = argparse.ArgumentParser(description="Send final delivery files via the local OpenClaw Telegram config")
    parser.add_argument("--config-dir", default=r"C:\Users\WIT_User\.openclaw")
    parser.add_argument("--file", action="append", required=True, help="File path to send")
    parser.add_argument("--caption", action="append", required=True, help="Caption for the matching --file")
    parser.add_argument("--fallback-updates", action="store_true", help="If the configured chat fails, try recent Telegram update chats")
    args = parser.parse_args()

    if len(args.file) != len(args.caption):
        raise SystemExit("--file and --caption counts must match")

    token, chat_id, proxy = load_telegram_config(Path(args.config_dir))
    chat_ids = [chat_id]
    if args.fallback_updates:
        for candidate in get_recent_chat_ids(token, proxy):
            if candidate not in chat_ids:
                chat_ids.append(candidate)

    all_ok = True
    for raw_path, caption in zip(args.file, args.caption):
        sent = False
        for candidate in chat_ids:
            if send_document(token, candidate, proxy, Path(raw_path).resolve(), caption):
                sent = True
                break
        all_ok = sent and all_ok
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
