from flask import Flask, request, jsonify
from flask_cors import CORS

import auth
import score_db

app = Flask(__name__)
CORS(app)  # Boshqa domendan (GitHub Pages/Netlify) kelgan so'rovlarga ruxsat berish

score_db.init_db()


MAX_SCORE = 1000


def min_seconds(score: int) -> float:
    """Shu ballga yetish uchun o'yinda kamida qancha vaqt kerak (index.html tezliklariga mos)."""
    return sum(240 / min(3.5, 2.0 + 0.25 * (k // 10)) / 60 for k in range(score))


def error(text, code=403):
    return jsonify({"ok": False, "error": text}), code


@app.route("/start_session", methods=["POST"])
def start_session():
    d = request.get_json(silent=True) or {}
    user_id = str(d.get("user_id", ""))
    username = str(d.get("username", ""))
    chat_id = str(d.get("chat_id") or "")
    if not auth.verify(user_id, username, chat_id, d.get("ts"), d.get("sig", "")):
        return error("imzo noto'g'ri")
    return jsonify({"ok": True, "session": score_db.create_session(user_id, username, chat_id)})


@app.route("/submit_score", methods=["POST"])
def submit_score():
    d = request.get_json(silent=True) or {}
    score = d.get("score")
    if type(score) is not int or not 0 <= score <= MAX_SCORE:
        return error("score noto'g'ri", 400)

    # Har bir sessiya faqat bir marta ishlatiladi
    row = score_db.take_session(str(d.get("session", "")))
    if row is None:
        return error("sessiya yo'q")
    user_id, username, chat_id, elapsed = row
    if float(elapsed) + 3 < min_seconds(score) * 0.85:
        return error("juda tez")

    score_db.update_score(user_id, username, score)
    if chat_id:
        score_db.update_group_score(chat_id, user_id, username, score)
    return jsonify({"ok": True})


@app.route("/top", methods=["GET"])
def top_scores():
    limit = request.args.get("limit", default=15, type=int)
    rows = score_db.get_top(limit)
    return jsonify({"top": [{"username": u, "score": s} for u, s in rows]})


@app.route("/rank", methods=["GET"])
def my_rank():
    user_id = str(request.args.get("user_id", "")).strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id kerak"}), 400
    score, rank = score_db.get_user_rank(user_id)
    if score is None:
        return jsonify({"ok": True, "found": False})
    return jsonify({"ok": True, "found": True, "score": score, "rank": rank})


@app.route("/group_top", methods=["GET"])
def group_top_scores():
    chat_id = str(request.args.get("chat_id", "")).strip()
    limit = request.args.get("limit", default=15, type=int)
    if not chat_id:
        return jsonify({"ok": False, "error": "chat_id kerak"}), 400
    rows = score_db.get_group_top(chat_id, limit)
    return jsonify({"top": [{"username": u, "score": s} for u, s in rows]})


@app.route("/group_rank", methods=["GET"])
def group_my_rank():
    chat_id = str(request.args.get("chat_id", "")).strip()
    user_id = str(request.args.get("user_id", "")).strip()
    if not chat_id or not user_id:
        return jsonify({"ok": False, "error": "chat_id va user_id kerak"}), 400
    score, rank = score_db.get_group_user_rank(chat_id, user_id)
    if score is None:
        return jsonify({"ok": True, "found": False})
    return jsonify({"ok": True, "found": True, "score": score, "rank": rank})


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    # Faqat shu faylni yakka o'zi test qilish uchun
    app.run(host="0.0.0.0", port=5000)
