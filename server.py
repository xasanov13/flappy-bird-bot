from flask import Flask, request, jsonify
from flask_cors import CORS

import score_db

app = Flask(__name__)
CORS(app)  # Boshqa domendan (GitHub Pages/Netlify) kelgan so'rovlarga ruxsat berish

score_db.init_db()


@app.route("/submit_score", methods=["POST"])
def submit_score():
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "")).strip()
    username = str(data.get("username", "Noma'lum")).strip()
    score = data.get("score")
    chat_id = data.get("chat_id")

    if not user_id or not isinstance(score, (int, float)):
        return jsonify({"ok": False, "error": "user_id yoki score noto'g'ri"}), 400

    score_db.update_score(user_id, username, int(score))

    # Agar bu o'yin bir guruhda ochilgan bo'lsa, guruhga xos reytingni ham yangilaymiz
    if chat_id:
        score_db.update_group_score(str(chat_id), user_id, username, int(score))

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
