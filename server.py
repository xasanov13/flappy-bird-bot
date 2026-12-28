import logging
from flask import Flask, request, jsonify
from flask_cors import CORS

import auth
import replay
import score_db

app = Flask(__name__)
CORS(app)  # Boshqa domendan (GitHub Pages/Netlify) kelgan so'rovlarga ruxsat berish

score_db.init_db()


def error(text, code=403):
    logging.warning("Natija rad etildi: %s", text)
    return jsonify({"ok": False, "error": text}), code


@app.route("/start_session", methods=["POST"])
def start_session():
    d = request.get_json(silent=True) or {}
    user_id = str(d.get("user_id", ""))
    username = str(d.get("username", ""))
    chat_id = str(d.get("chat_id") or "")
    if not auth.verify(user_id, username, chat_id, d.get("ts"), d.get("sig", "")):
        return error("imzo noto'g'ri")
    if score_db.is_banned(user_id):
        return error("bloklangan")
    session, seed = score_db.create_session(user_id, username, chat_id)
    return jsonify({"ok": True, "session": session, "seed": seed})


@app.route("/submit_score", methods=["POST"])
def submit_score():
    d = request.get_json(silent=True) or {}

    # Har bir sessiya faqat bir marta ishlatiladi
    row = score_db.take_session(str(d.get("session", "")))
    if row is None:
        return error("sessiya yo'q")
    user_id, username, chat_id, elapsed, seed = row

    # Brauzer yuborgan ballga ishonmaymiz: o'yinni o'zimiz qayta o'ynaymiz
    result = replay.simulate(int(seed), d.get("h"), d.get("taps"))
    if result is None:
        return error("o'yin noto'g'ri", 400)
    score, frames = result
    logging.warning("Natija: %s ball=%s kadr=%s vaqt=%.0f", username, score, frames, float(elapsed))
    if float(elapsed) + 3 < frames / 60 * 0.95:
        return error("juda tez")

    if score_db.is_banned(user_id):
        return error("bloklangan")

    score_db.update_score(user_id, username, score)
    if chat_id:
        score_db.update_group_score(chat_id, user_id, username, score)
    return jsonify({"ok": True, "score": score})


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
