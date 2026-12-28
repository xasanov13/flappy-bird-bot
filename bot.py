import logging
import os
import threading
import time
from urllib.parse import urlencode

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

import auth
import score_db
from server import app as flask_app

# .env faylidan sozlamalarni o'qib olish
load_dotenv()

# ====== SOZLAMALAR ======
# Bu qiymatlar endi kodda emas, .env faylida saqlanadi (xavfsizroq)
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
GAME_SHORT_NAME = os.environ.get("GAME_SHORT_NAME", "")
GAME_URL = os.environ.get("GAME_URL", "")
SCORE_SERVER_PORT = int(os.environ.get("PORT", 5000))

if not BOT_TOKEN or not GAME_SHORT_NAME or not GAME_URL:
    raise SystemExit(
        "Xatolik: .env faylida BOT_TOKEN, GAME_SHORT_NAME va GAME_URL to'ldirilmagan!\n"
        "Iltimos .env.example fayliga qarab .env faylini yarating."
    )

# Loglarni yoqish (xatoliklarni ko'rish uchun juda foydali)
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/start buyrug'i - foydalanuvchini kutib olish va o'yin taklif qilish"""
    user = update.effective_user
    text = (
        f"Salom, {user.first_name}! 👋\n\n"
        "Men \"Uchuvchi Qush\" (Flappy Bird) o'yin botiman.\n"
        "O'ynash uchun /play buyrug'ini yuboring."
    )
    await update.message.reply_text(text)


async def play(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/play buyrug'i - o'yin kartochkasini yuborish"""
    # Telegram o'zi avtomatik "O'ynash" tugmasini qo'shadi,
    # qo'lda tugma yaratish shart emas (aks holda xato beradi).
    await update.message.reply_game(game_short_name=GAME_SHORT_NAME)


async def game_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Foydalanuvchi 'O'ynash' tugmasini bosganda o'yin sahifasini ochish"""
    query = update.callback_query
    user = query.from_user

    # O'yin sahifasiga foydalanuvchi va chat ma'lumotlarini URL parametr
    # sifatida qo'shamiz. chat_id borligi o'yinga "bu guruh o'yini" ekanini
    # bildiradi, shunda ochko guruhga xos reytingga ham yoziladi.
    params = {
        "user_id": user.id,
        "username": user.full_name[:32],  # profildagi ism (nik)
    }
    if query.message is not None and query.message.chat.type in ("group", "supergroup"):
        params["chat_id"] = query.message.chat.id

    # Reytingdagi eski nomni ham nikka almashtiramiz
    score_db.update_name(str(user.id), params["username"])
    score_db.save_player(str(user.id), params["username"], user.username or "")

    # Imzo: havoladagi ma'lumotni o'zgartirib bo'lmaydi
    params["ts"] = int(time.time())
    params["sig"] = auth.sign(
        params["user_id"], params["username"], params.get("chat_id"), params["ts"]
    )

    url_with_params = f"{GAME_URL}?{urlencode(params)}"
    await query.answer(url=url_with_params)


async def highscores(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/reyting buyrug'i - guruhda bo'lsa guruh reytingini, aks holda umumiy reytingni ko'rsatadi"""
    chat = update.effective_chat
    user = update.effective_user
    is_group = chat.type in ("group", "supergroup")

    if is_group:
        top = score_db.get_group_top(str(chat.id), 15)
        title = f"🏆 {chat.title} guruhi reytingi:\n"
        own_score, own_rank = score_db.get_group_user_rank(str(chat.id), str(user.id))
    else:
        top = score_db.get_top(15)
        title = "🏆 Eng yaxshi natijalar:\n"
        own_score, own_rank = score_db.get_user_rank(str(user.id))

    # Admin shaxsiy chatda @username ham ko'radi
    if is_admin(update) and not is_group:
        top = []
        for uid, nick, score, tg in score_db.get_top_admin(30):
            if not tg:
                try:
                    tg = (await context.bot.get_chat(int(uid))).username or ""
                    if tg:
                        score_db.save_player(uid, nick, tg)
                except Exception:  # bot bu odamni ko'ra olmasa, nik qoladi
                    tg = ""
            top.append((f"{nick} (@{tg})" if tg else nick, score))

    if not top:
        msg = (
            "Bu guruhda hozircha hech kim o'ynamagan. Birinchi bo'ling! /play"
            if is_group
            else "Hozircha hech kim o'ynamagan. Birinchi bo'ling! /play"
        )
        await update.message.reply_text(msg)
        return

    lines = [title]
    medals = ["🥇", "🥈", "🥉"]
    for i, (username, score) in enumerate(top):
        prefix = medals[i] if i < 3 else f"{i + 1}."
        lines.append(f"{prefix} {username} — {score} ochko")

    if own_score is not None and own_rank > 15:
        lines.append(f"\nSizning natijangiz: {own_score} ochko ({own_rank}-o'rin)")

    await update.message.reply_text("\n".join(lines))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "Buyruqlar:\n"
        "/start - Botni ishga tushirish\n"
        "/play - O'yinni boshlash\n"
        "/reyting - Eng yaxshi natijalarni ko'rish\n"
        "/help - Yordam"
    )
    await update.message.reply_text(text)


ADMIN_USERNAME = "xxauzz"


def is_admin(update: Update) -> bool:
    return (update.effective_user.username or "").lower() == ADMIN_USERNAME


async def my_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Sizning ID: {update.effective_user.id}")


async def ban_player(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/ban Ism Familiya"""
    if not is_admin(update):
        return
    count = score_db.ban(" ".join(context.args))
    await update.message.reply_text(f"Bloklandi: {count} ta o'yinchi")


async def restore_score(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/tikla 160 Ism Familiya"""
    if not is_admin(update):
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Namuna: /tikla 160 Ism Familiya")
        return
    count = score_db.set_score(" ".join(context.args[1:]), int(context.args[0]))
    await update.message.reply_text(f"Yangilandi: {count} ta o'yinchi")


async def admin_by_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/ochir Ism - natijani o'chirish, /unban - barcha bloklarni ochish"""
    if not is_admin(update):
        return
    name = " ".join(context.args)
    if update.message.text.startswith("/unban"):
        count = score_db.unban_all()
    else:
        count = score_db.delete_scores(name)
    await update.message.reply_text(f"Bajarildi: {count} ta o'yinchi")


def run_score_server():
    """Reyting serverini (Flask) alohida oqimda ishga tushirish"""
    flask_app.run(host="0.0.0.0", port=SCORE_SERVER_PORT, use_reloader=False)


def main() -> None:
    """Botni ishga tushirish"""
    # Reyting serverini fon rejimida ishga tushiramiz
    server_thread = threading.Thread(target=run_score_server, daemon=True)
    server_thread.start()

    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("play", play))
    application.add_handler(CommandHandler("reyting", highscores))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("id", my_id))
    application.add_handler(CommandHandler("ban", ban_player))
    application.add_handler(CommandHandler("tikla", restore_score))
    application.add_handler(CommandHandler(["ochir", "unban"], admin_by_name))
    application.add_handler(CallbackQueryHandler(game_callback))

    print("Bot ishga tushdi... To'xtatish uchun Ctrl+C bosing.")
    application.run_polling()


if __name__ == "__main__":
    main()
