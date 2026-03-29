"""Interactive Telegram bot setup wizard.

Validates a bot token via the Telegram API, auto-detects or prompts for
the chat ID, sends a test message, and persists credentials to .env.
"""

from __future__ import annotations

import logging
from pathlib import Path

import click
import httpx

logger = logging.getLogger(__name__)

_TELEGRAM_BASE = "https://api.telegram.org"


async def validate_telegram_token(token: str) -> dict | None:
    """Validate a Telegram bot token via the getMe API endpoint.

    Args:
        token: The bot token to validate (from BotFather).

    Returns:
        The bot info dict (e.g. {"id": ..., "username": ...}) if valid,
        or None if the token is invalid or the request fails.
    """
    url = f"{_TELEGRAM_BASE}/bot{token}/getMe"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            if response.status_code == 200:
                data = response.json()
                if data.get("ok"):
                    return data["result"]
    except httpx.RequestError as exc:
        logger.warning("Token validation request failed: %s", exc)
    return None


async def send_test_message(token: str, chat_id: str, text: str) -> bool:
    """Send a test message to verify the chat ID is reachable.

    Args:
        token: Valid Telegram bot token.
        chat_id: Target chat ID (as string).
        text: Message text to send.

    Returns:
        True if the message was sent successfully, False otherwise.
    """
    url = f"{_TELEGRAM_BASE}/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, json={"chat_id": chat_id, "text": text})
            if response.status_code == 200:
                data = response.json()
                return bool(data.get("ok"))
    except httpx.RequestError as exc:
        logger.warning("Test message request failed: %s", exc)
    return False


async def auto_detect_chat_id(token: str) -> str | None:
    """Attempt to auto-detect the chat ID from recent /start messages.

    Fetches the last 10 updates from the bot and looks for a /start
    command, extracting the sender's chat ID.

    Args:
        token: Valid Telegram bot token.

    Returns:
        Chat ID as a string if a /start message was found, None otherwise.
    """
    url = f"{_TELEGRAM_BASE}/bot{token}/getUpdates?limit=10"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            if response.status_code != 200:
                return None
            data = response.json()
            if not data.get("ok"):
                return None
            for update in data.get("result", []):
                message = update.get("message", {})
                text = message.get("text", "")
                if text.startswith("/start"):
                    chat_id = message.get("chat", {}).get("id")
                    if chat_id is not None:
                        return str(chat_id)
    except httpx.RequestError as exc:
        logger.warning("Auto-detect chat ID request failed: %s", exc)
    return None


async def run_setup_wizard() -> bool:
    """Run the interactive Telegram bot setup wizard.

    Steps:
        1. Prompt for bot token and validate via Telegram getMe API.
        2. Offer auto-detect or manual entry of chat ID.
        3. Send a test message to confirm connectivity.
        4. Persist TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to .env.

    Returns:
        True on successful setup, False if token validation fails.
    """
    from dotenv import set_key

    click.echo("=== Scout Telegram Setup Wizard ===")
    click.echo()

    # Step 1: Bot token
    token = click.prompt("Enter your Telegram bot token (from BotFather)")
    click.echo("Validating token...")

    bot_info = await validate_telegram_token(token)
    if bot_info is None:
        click.echo("Error: Invalid token or unable to reach Telegram API.", err=True)
        click.echo("Make sure the token is correct and you have internet access.", err=True)
        return False

    bot_username = bot_info.get("username", "your bot")
    click.echo(f"Connected to @{bot_username} successfully.")
    click.echo()

    # Step 2: Chat ID — offer auto-detect first
    click.echo(f"To auto-detect your chat ID, open Telegram, send /start to @{bot_username},")
    click.echo("then press Enter below.")

    auto_detect = click.confirm("Try auto-detect chat ID?", default=True)
    chat_id: str | None = None

    if auto_detect:
        click.pause("Press Enter after sending /start to the bot...")
        chat_id = await auto_detect_chat_id(token)
        if chat_id:
            click.echo(f"Auto-detected chat ID: {chat_id}")
        else:
            click.echo("Auto-detect failed (no /start found in recent updates).")

    if chat_id is None:
        chat_id = click.prompt("Enter your Telegram chat ID manually")

    # Step 3: Send test message
    click.echo("Sending test message...")
    success = await send_test_message(token, chat_id, "Scout Telegram setup successful!")
    if success:
        click.echo("Test message sent successfully.")
    else:
        click.echo("Warning: Could not send test message. Credentials will still be saved.")
        click.echo("Check that the chat ID is correct and the bot has permission to message you.")

    # Step 4: Persist to .env
    env_path = Path(".env")
    if not env_path.exists():
        env_path.touch()

    set_key(str(env_path), "TELEGRAM_BOT_TOKEN", token)
    set_key(str(env_path), "TELEGRAM_CHAT_ID", chat_id)

    click.echo()
    click.echo(f"Credentials saved to {env_path}.")
    click.echo("Telegram setup complete!")
    return True
