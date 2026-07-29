import sqlite3
from contextlib import closing

DB_PATH = "scores.db"


def init_db():
    """Ma'lumotlar bazasini va jadvalni yaratish (agar mavjud bo'lmasa)"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scores (
                user_id TEXT PRIMARY KEY,
                username TEXT,
                best_score INTEGER
            )
            """
        )
        conn.commit()


def update_score(user_id: str, username: str, score: int) -> None:
    """Foydalanuvchining eng yaxshi natijasini yangilash (faqat oshgan holda)"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        cur = conn.execute(
            "SELECT best_score FROM scores WHERE user_id = ?", (user_id,)
        )
        row = cur.fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO scores (user_id, username, best_score) VALUES (?, ?, ?)",
                (user_id, username, score),
            )
        elif score > row[0]:
            conn.execute(
                "UPDATE scores SET best_score = ?, username = ? WHERE user_id = ?",
                (score, username, user_id),
            )
        conn.commit()


def get_top(limit: int = 15):
    """Eng yuqori natijalar ro'yxatini olish"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        cur = conn.execute(
            "SELECT username, best_score FROM scores ORDER BY best_score DESC LIMIT ?",
            (limit,),
        )
        return cur.fetchall()


def get_user_rank(user_id: str):
    """Foydalanuvchining o'z natijasi va reytingdagi o'rnini olish"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        cur = conn.execute(
            "SELECT best_score FROM scores WHERE user_id = ?", (user_id,)
        )
        row = cur.fetchone()
        if row is None:
            return None, None
        score = row[0]
        cur = conn.execute(
            "SELECT COUNT(*) FROM scores WHERE best_score > ?", (score,)
        )
        rank = cur.fetchone()[0] + 1
        return score, rank
