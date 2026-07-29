import logging
import os
import threading
from urllib.parse import urlencode

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

import score_db
from server import app as flask_app

load_dotenv()

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
GAME_SHORT_NAME = os.environ.get("GAME_SHORT_NAME", "")
GAME_URL = os.environ.get("GAME_URL", "")
SCORE_SERVER_PORT = int(os.environ.get("PORT", 5000))

if not BOT_TOKEN or not GAME_SHORT_NAME or not GAME_URL:
    raise SystemExit(
        "Xatolik: .env faylida BOT_TOKEN, GAME_SHORT_NAME va GAME_URL to'ldirilmagan!\n"
        "Iltimos .env.example fayliga qarab .env faylini yarating."
    )

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    text = (
        f"Salom, {user.first_name}! 👋\n\n"
        "Men \"Uchuvchi Qush\" (Flappy Bird) o'yin botiman.\n"
        "O'ynash uchun /play buyrug'ini yuboring."
    )
    await update.message.reply_text(text)


async def play(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_game(game_short_name=GAME_SHORT_NAME)


async def game_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user = query.from_user

    params = urlencode({
        "user_id": user.id,
        "username": user.username or user.first_name or "Noma'lum",
    })
    url_with_params = f"{GAME_URL}?{params}"
    await query.answer(url=url_with_params)


async def highscores(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    top = score_db.get_top(15)
    if not top:
        await update.message.reply_text("Hozircha hech kim o'ynamagan. Birinchi bo'ling! /play")
        return

    lines = ["🏆 *Eng yaxshi natijalar:*\n"]
    medals = ["🥇", "🥈", "🥉"]
    for i, (username, score) in enumerate(top):
        prefix = medals[i] if i < 3 else f"{i + 1}."
        lines.append(f"{prefix} {username} — {score} ochko")

    user = update.effective_user
    own_score, own_rank = score_db.get_user_rank(str(user.id))
    if own_score is not None and own_rank > 15:
        lines.append(f"\nSizning natijangiz: {own_score} ochko ({own_rank}-o'rin)")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "Buyruqlar:\n"
        "/start - Botni ishga tushirish\n"
        "/play - O'yinni boshlash\n"
        "/reyting - Eng yaxshi natijalarni ko'rish\n"
        "/help - Yordam"
    )
    await update.message.reply_text(text)


def run_score_server():
    flask_app.run(host="0.0.0.0", port=SCORE_SERVER_PORT, use_reloader=False)


def main() -> None:
    server_thread = threading.Thread(target=run_score_server, daemon=True)
    server_thread.start()

    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("play", play))
    application.add_handler(CommandHandler("reyting", highscores))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CallbackQueryHandler(game_callback))

    print("Bot ishga tushdi... To'xtatish uchun Ctrl+C bosing.")
    application.run_polling()


if __name__ == "__main__":
    main()
