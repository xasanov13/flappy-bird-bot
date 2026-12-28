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
            cur.execute("CREATE TABLE IF NOT EXISTS players (user_id TEXT PRIMARY KEY, nick TEXT, tg TEXT)")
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


# ===== Admin =====

def _query(sql: str, params=()):
    with closing(get_conn()) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall() if cur.description else cur.rowcount
        conn.commit()
    return rows


def save_player(user_id: str, nick: str, tg: str) -> None:
    _query(
        "INSERT INTO players (user_id, nick, tg) VALUES (%s, %s, %s) "
        "ON CONFLICT (user_id) DO UPDATE SET nick = EXCLUDED.nick, tg = EXCLUDED.tg",
        (user_id, nick, tg),
    )


def get_top_admin(limit: int = 15, chat_id: str = None):
    """(user_id, nick, ball, username) ro'yxati."""
    return _query(
        "SELECT s.user_id, s.username, s.best_score, p.tg FROM scores s "
        "LEFT JOIN players p ON p.user_id = s.user_id ORDER BY s.best_score DESC LIMIT %s",
        (limit,),
    )


def find_ids(who: str):
    """@username yoki nik bo'yicha o'yinchilarni topadi."""
    if who.startswith("@"):
        rows = _query("SELECT user_id FROM players WHERE lower(tg) = %s", (who[1:].lower(),))
    else:
        rows = _query(
            "SELECT user_id FROM players WHERE nick = %s "
            "UNION SELECT user_id FROM scores WHERE username = %s", (who, who))
    return [r[0] for r in rows]


def delete_scores(who: str) -> int:
    ids = find_ids(who)
    for uid in ids:
        _query("DELETE FROM scores WHERE user_id = %s", (uid,))
        _query("DELETE FROM group_scores WHERE user_id = %s", (uid,))
    return len(ids)


def ban(who: str) -> int:
    ids = find_ids(who)
    for uid in ids:
        _query("INSERT INTO banned (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
        _query("DELETE FROM sessions WHERE user_id = %s", (uid,))
    delete_scores(who)
    return len(ids)


def set_score(who: str, score: int) -> int:
    """Ro'yxatda yo'q o'yinchiga ham ball yozadi."""
    ids = find_ids(who)
    for uid in ids:
        _query(
            "INSERT INTO scores (user_id, username, best_score) VALUES (%s, "
            "COALESCE((SELECT nick FROM players WHERE user_id = %s), %s), %s) "
            "ON CONFLICT (user_id) DO UPDATE SET best_score = EXCLUDED.best_score",
            (uid, uid, who, score),
        )
        _query("UPDATE group_scores SET best_score = %s WHERE user_id = %s", (score, uid))
    return len(ids)


def unban_all() -> int:
    return _query("DELETE FROM banned")
