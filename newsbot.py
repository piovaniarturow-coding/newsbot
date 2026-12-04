import asyncio
import hashlib
import html
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Set
from urllib.parse import urlsplit

import feedparser
from deep_translator import GoogleTranslator
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes


logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("newsbot")


@dataclass
class BotConfig:
    token: str
    channel_id: str
    check_interval_minutes: int
    max_posts_per_run: int
    feeds: List[str]
    state_path: str
    operator_ids: Set[int]


def load_config() -> BotConfig:
    load_dotenv(Path(__file__).with_name(".env"))
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    channel_id = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()

    feeds_raw = os.getenv("NEWS_FEEDS", "")
    feeds = [f.strip() for f in feeds_raw.split(",") if f.strip()]

    if not token:
        raise ValueError("Missing TELEGRAM_BOT_TOKEN in environment.")
    if not channel_id:
        raise ValueError("Missing TELEGRAM_CHANNEL_ID in environment.")
    if not feeds:
        raise ValueError("Missing NEWS_FEEDS in environment.")
    if not all(is_web_url(feed) for feed in feeds):
        raise ValueError("NEWS_FEEDS must contain HTTP or HTTPS URLs.")

    state_path = os.getenv("POSTED_STATE_PATH", "").strip() or "posted_ids.json"
    interval = int(os.getenv("CHECK_INTERVAL_MINUTES", "20"))
    max_posts = int(os.getenv("MAX_POSTS_PER_RUN", "3"))
    operators = {int(value) for value in os.getenv("TELEGRAM_OPERATOR_IDS", "").split(",") if value.strip()}
    if interval < 1 or max_posts < 1 or any(user_id < 1 for user_id in operators):
        raise ValueError("The interval, post limit and operator IDs must be positive.")

    return BotConfig(
        token=token,
        channel_id=channel_id,
        check_interval_minutes=interval,
        max_posts_per_run=max_posts,
        feeds=feeds,
        state_path=state_path,
        operator_ids=operators,
    )


def is_web_url(value: str) -> bool:
    try:
        url = urlsplit(value)
        return url.scheme in {"http", "https"} and bool(url.hostname)
    except ValueError:
        return False


def translate_to_italian(text: str) -> str:
    if not text:
        return ""
    try:
        translator = GoogleTranslator(source="auto", target="it")
        return translator.translate(text)
    except Exception:
        logger.warning("Translation failed, using original text")
        return text


def clean_text(text: str) -> str:
    """
    Rimuove tag HTML e normalizza gli spazi.
    Serve per evitare che i feed portino <p>...</p> dentro al messaggio Telegram.
    """
    text = html.unescape(text or "")
    # Rimuove tutto ciò che sembra un tag HTML.
    text = re.sub(r"<[^>]+>", " ", text)
    # Normalizza whitespace.
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_entries(feed_urls: List[str]) -> List[dict]:
    entries = []
    for url in feed_urls:
        parsed = feedparser.parse(url)
        for entry in parsed.entries:
            entry_id = entry.get("id") or entry.get("link") or entry.get("title")
            if not entry_id:
                continue
            entries.append(
                {
                    "id": entry_id,
                    "title": clean_text(entry.get("title", "")),
                    "summary": clean_text(entry.get("summary", "") or entry.get("description", "")),
                    "link": entry.get("link", "").strip(),
                    "source": parsed.feed.get("title", url),
                }
            )
    return entries


def entry_dedupe_key(entry: dict) -> str:
    """
    Stable key so we never repost the same item.
    Prefer link; fall back to id/title/source.
    """
    base = (entry.get("link") or entry.get("id") or entry.get("title") or entry.get("source") or "").strip()
    if not base:
        # As a last resort, make sure we don't crash.
        base = json.dumps(entry, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def load_posted_keys(state_path: str) -> Set[str]:
    path = Path(state_path)
    if not path.is_absolute():
        path = Path(__file__).parent / path
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return set()
        return {str(x) for x in data}
    except Exception:  # noqa: BLE001
        logger.warning("Could not load state file. Starting fresh: %s", path)
        return set()


def save_posted_keys(state_path: str, posted_keys: Set[str]) -> None:
    path = Path(state_path)
    if not path.is_absolute():
        path = Path(__file__).parent / path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(
        json.dumps(sorted(posted_keys), ensure_ascii=False),
        encoding="utf-8",
    )
    tmp_path.replace(path)


def build_message(entry: dict) -> str:
    translated_title = clean_text(translate_to_italian(entry["title"]))
    translated_summary = clean_text(translate_to_italian(entry["summary"]))
    summary_cut = translated_summary[:500] + ("..." if len(translated_summary) > 500 else "")

    source_html = html.escape(clean_text(entry.get("source", ""))[:160])
    title_html = html.escape(translated_title[:300])
    summary_html = html.escape(summary_cut)

    link = entry.get("link", "").strip()
    if is_web_url(link):
        # Use Telegram HTML <a> so the URL is clickable.
        link_html = f'<a href="{html.escape(link, quote=True)}">Leggi</a>'
    else:
        link_html = "Leggi: (link non disponibile)"

    return (
        f"📰 <b>{title_html}</b>\n"
        f"Fonte: {source_html}\n\n"
        f"{summary_html}\n\n"
        f"{link_html}"
    )


async def post_news(context: ContextTypes.DEFAULT_TYPE) -> int:
    async with context.application.bot_data["posting_lock"]:
        return await publish_news(context)


async def publish_news(context: ContextTypes.DEFAULT_TYPE) -> int:
    config: BotConfig = context.application.bot_data["config"]
    posted_keys: Set[str] = context.application.bot_data.setdefault("posted_keys", set())
    state_path: str = context.application.bot_data["state_path"]

    entries = await asyncio.to_thread(parse_entries, config.feeds)
    posts_sent = 0
    for entry in entries:
        if posts_sent >= config.max_posts_per_run:
            break
        key = entry_dedupe_key(entry)
        if key in posted_keys:
            continue
        message = await asyncio.to_thread(build_message, entry)
        try:
            await context.bot.send_message(
                chat_id=config.channel_id,
                text=message,
                parse_mode="HTML",
                disable_web_page_preview=False,
            )
        except Exception as exc:
            logger.error("Failed to send message (%s)", type(exc).__name__)
            continue
        posted_keys.add(key)
        posts_sent += 1
        try:
            save_posted_keys(state_path, posted_keys)
        except OSError:
            logger.error("Could not save publication history; check the state directory permissions")
            break

    logger.info("Run completed at %s | sent=%s", datetime.now(timezone.utc), posts_sent)
    return posts_sent


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: BotConfig = context.application.bot_data["config"]
    if update.effective_user and update.effective_user.id in config.operator_ids:
        await update.effective_message.reply_text(
            "Bot online.\n/postnow – pubblica le notizie nuove\n/status – mostra la configurazione"
        )
    else:
        await update.effective_message.reply_text("Bot online.")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: BotConfig = context.application.bot_data["config"]
    if not update.effective_user or update.effective_user.id not in config.operator_ids:
        await update.effective_message.reply_text("Comando riservato agli operatori.")
        return
    await update.effective_message.reply_text(
        f"Canali feed: {len(config.feeds)}\n"
        f"Intervallo: {config.check_interval_minutes} minuti\n"
        f"Max post per ciclo: {config.max_posts_per_run}"
    )


async def postnow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: BotConfig = context.application.bot_data["config"]
    if not update.effective_user or update.effective_user.id not in config.operator_ids:
        await update.effective_message.reply_text("Comando riservato agli operatori.")
        return
    sent = await post_news(context)
    await update.effective_message.reply_text(f"Notizie pubblicate: {sent}.")


def main() -> None:
    config = load_config()
    app = Application.builder().token(config.token).build()
    app.bot_data["config"] = config
    app.bot_data["state_path"] = config.state_path
    app.bot_data["posted_keys"] = load_posted_keys(config.state_path)
    app.bot_data["posting_lock"] = asyncio.Lock()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("postnow", postnow))

    # Pubblica subito dopo l'avvio, poi continua ad intervalli regolari.
    app.job_queue.run_repeating(post_news, interval=config.check_interval_minutes * 60, first=1)
    logger.info("Bot started. Checking feeds every %s minutes.", config.check_interval_minutes)
    app.run_polling()


if __name__ == "__main__":
    main()
