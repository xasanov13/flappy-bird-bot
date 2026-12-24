"""O'yin havolasini imzolash va tekshirish."""
import hashlib
import hmac
import os
import time


def sign(user_id, username, chat_id, ts) -> str:
    key = hashlib.sha256(("score:" + os.environ.get("BOT_TOKEN", "")).encode()).digest()
    msg = "\n".join([str(user_id), str(username), str(chat_id or ""), str(ts)])
    return hmac.new(key, msg.encode(), hashlib.sha256).hexdigest()


def verify(user_id, username, chat_id, ts, sig) -> bool:
    try:
        fresh = 0 <= time.time() - int(ts) < 86400  # havola 24 soat amal qiladi
    except (TypeError, ValueError):
        return False
    good = sign(user_id, username, chat_id, ts)
    return fresh and hmac.compare_digest(good.encode(), str(sig).encode())
