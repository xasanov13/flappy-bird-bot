import os
import uuid
import secrets
from contextlib import closing

import psycopg2

DATABASE_URL = os.environ.get("DATABASE_URL", "")


def get_conn():
    return psycopg2.connect(DATABASE_URL)


def init_db():
    """Ma'lumotlar bazasini va jadvalni yaratish (agar mavjud bo'lmasa)"""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS scores (
                    user_id TEXT PRIMARY KEY,
                    username TEXT,
                    best_score INTEGER
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS group_scores (
                    chat_id TEXT,
                    user_id TEXT,
                    username TEXT,
                    best_score INTEGER,
                    PRIMARY KEY (chat_id, user_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT UNIQUE,
                    username TEXT,
                    chat_id TEXT,
                    started TIMESTAMPTZ DEFAULT now()
                )
                """
            )
            cur.execute("ALTER TABLE sessions ADD COLUMN IF NOT EXISTS seed BIGINT DEFAULT 0")
            cur.execute("CREATE TABLE IF NOT EXISTS banned (user_id TEXT PRIMARY KEY)")
            # Qo'lda soxtalashtirilgan natija
            for table in ("scores", "group_scores"):
                cur.execute(
                    f"DELETE FROM {table} WHERE best_score = 500 AND username IN (%s, %s)",
                    ("Doniyor Negmatov", "donik_43"),
                )
            # Soxta (imkonsiz) natijalarni tozalash
            cur.execute("DELETE FROM scores WHERE best_score > 1000")
            cur.execute("DELETE FROM group_scores WHERE best_score > 1000")
        conn.commit()


def create_session(user_id: str, username: str, chat_id: str):
    sid = uuid.uuid4().hex
    seed = secrets.randbits(32)
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO sessions (id, user_id, username, chat_id, seed)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (user_id) DO UPDATE
                SET id = EXCLUDED.id, username = EXCLUDED.username,
                    chat_id = EXCLUDED.chat_id, seed = EXCLUDED.seed, started = now()
                """,
                (sid, user_id, username, chat_id, seed),
            )
        conn.commit()
    return sid, seed


def take_session(sid: str):
    """Sessiyani o'chirib, ma'lumotlarini qaytaradi (bo'lmasa None)."""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM sessions WHERE id = %s RETURNING user_id, username, chat_id, "
                "EXTRACT(EPOCH FROM now() - started), seed",
                (sid,),
            )
            row = cur.fetchone()
        conn.commit()
    return row


def update_name(user_id: str, username: str) -> None:
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE scores SET username = %s WHERE user_id = %s", (username, user_id))
            cur.execute("UPDATE group_scores SET username = %s WHERE user_id = %s", (username, user_id))
        conn.commit()


def is_banned(user_id: str) -> bool:
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM banned WHERE user_id = %s", (user_id,))
            return cur.fetchone() is not None


def ban(name: str) -> int:
    """Nomi mos o'yinchilarni bloklaydi va natijalarini o'chiradi."""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO banned SELECT user_id FROM scores WHERE username = %s "
                "ON CONFLICT DO NOTHING", (name,))
            cur.execute("DELETE FROM group_scores WHERE username = %s", (name,))
            cur.execute("DELETE FROM scores WHERE username = %s", (name,))
            count = cur.rowcount
        conn.commit()
    return count


def set_score(name: str, score: int) -> int:
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE group_scores SET best_score = %s WHERE username = %s", (score, name))
            cur.execute("UPDATE scores SET best_score = %s WHERE username = %s", (score, name))
            count = cur.rowcount
        conn.commit()
    return count


def update_score(user_id: str, username: str, score: int) -> None:
    """Foydalanuvchining eng yaxshi natijasini yangilash (faqat oshgan holda)"""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO scores (user_id, username, best_score)
                VALUES (%s, %s, %s)
                ON CONFLICT (user_id) DO UPDATE
                SET username = EXCLUDED.username,
                    best_score = EXCLUDED.best_score
                WHERE scores.best_score < EXCLUDED.best_score
                """,
                (user_id, username, score),
            )
        conn.commit()


def get_top(limit: int = 15):
    """Eng yuqori natijalar ro'yxatini olish"""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT username, best_score FROM scores ORDER BY best_score DESC LIMIT %s",
                (limit,),
            )
            return cur.fetchall()


def get_user_rank(user_id: str):
    """Foydalanuvchining o'z natijasi va reytingdagi o'rnini olish"""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT best_score FROM scores WHERE user_id = %s", (user_id,)
            )
            row = cur.fetchone()
            if row is None:
                return None, None
            score = row[0]
            cur.execute(
                "SELECT COUNT(*) FROM scores WHERE best_score > %s", (score,)
            )
            rank = cur.fetchone()[0] + 1
            return score, rank


# ===== Guruhga xos reyting =====

def update_group_score(chat_id: str, user_id: str, username: str, score: int) -> None:
    """Foydalanuvchining shu guruhdagi eng yaxshi natijasini yangilash"""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO group_scores (chat_id, user_id, username, best_score)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (chat_id, user_id) DO UPDATE
                SET username = EXCLUDED.username,
                    best_score = EXCLUDED.best_score
                WHERE group_scores.best_score < EXCLUDED.best_score
                """,
                (chat_id, user_id, username, score),
            )
        conn.commit()


def get_group_top(chat_id: str, limit: int = 15):
    """Shu guruhdagi eng yuqori natijalar ro'yxatini olish"""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT username, best_score FROM group_scores WHERE chat_id = %s "
                "ORDER BY best_score DESC LIMIT %s",
                (chat_id, limit),
            )
            return cur.fetchall()


def get_group_user_rank(chat_id: str, user_id: str):
    """Foydalanuvchining shu guruhdagi o'rnini olish"""
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT best_score FROM group_scores WHERE chat_id = %s AND user_id = %s",
                (chat_id, user_id),
            )
            row = cur.fetchone()
            if row is None:
                return None, None
            score = row[0]
            cur.execute(
                "SELECT COUNT(*) FROM group_scores WHERE chat_id = %s AND best_score > %s",
                (chat_id, score),
            )
            rank = cur.fetchone()[0] + 1
            return score, rank


def delete_scores(name: str) -> int:
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM group_scores WHERE username = %s", (name,))
            cur.execute("DELETE FROM scores WHERE username = %s", (name,))
            count = cur.rowcount
        conn.commit()
    return count


def unban_all() -> int:
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM banned")
            count = cur.rowcount
        conn.commit()
    return count
