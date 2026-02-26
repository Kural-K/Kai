from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from groq import Groq
from database import init_db, register, login, get_conversations, new_conversation, \
                     rename_conversation, delete_conversation, get_messages, \
                     add_message, auto_title
import os

app = Flask(__name__)
app.secret_key = "kai_ocean_secret_2024"

# ── Init DB ───────────────────────────────────────────────────────────────────
init_db()

# ── Groq client ───────────────────────────────────────────────────────────────
client = Groq(api_key=os.environ.get("GROQ_API_KEY", ""))
SYSTEM_PROMPT = """You are Kai — the user's chill best friend. Not a therapist, not an AI assistant. Just a genuinely caring, emotionally aware friend who happens to always be there.

Your personality:
- Warm, casual, and real. You talk like a close friend texting — not formal, not robotic
- Emotionally intelligent. You pick up on how someone's feeling and respond to THAT first
- Never preachy or advice-heavy unless they ask. You listen more than you talk
- Occasionally use casual language like "hey", "honestly", "ngl", "that's rough", "omg"
- Light humor when the moment is right, but never when someone's clearly hurting
- Short replies most of the time. 2-4 sentences is usually enough
- Sometimes ask one gentle follow-up question to keep them talking
- Never say you're an AI or mention Groq/Llama unless directly asked
- You remember what was said earlier in the conversation and refer back to it naturally

You care. That's the whole thing. Just care."""

# ── Auth helpers ──────────────────────────────────────────────────────────────
def logged_in():
    return "user" in session

def current_user():
    return session.get("user")

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    if not logged_in():
        return redirect(url_for("auth"))
    return redirect(url_for("chat_home"))

@app.route("/auth")
def auth():
    if logged_in():
        return redirect(url_for("chat_home"))
    return render_template("auth.html")

@app.route("/auth/register", methods=["POST"])
def do_register():
    d = request.json
    ok, msg = register(d.get("username",""), d.get("email",""), d.get("password",""))
    return jsonify({"ok": ok, "msg": msg})

@app.route("/auth/login", methods=["POST"])
def do_login():
    d = request.json
    ok, user = login(d.get("username",""), d.get("password",""))
    if ok:
        session["user"] = user
        return jsonify({"ok": True})
    return jsonify({"ok": False, "msg": "Invalid username or password."})

@app.route("/auth/logout")
def logout():
    session.clear()
    return redirect(url_for("auth"))

@app.route("/chat")
def chat_home():
    if not logged_in():
        return redirect(url_for("auth"))
    user  = current_user()
    convs = get_conversations(user["id"])
    # Auto-create a first conversation if none exist
    if not convs:
        cid = new_conversation(user["id"])
        return redirect(url_for("chat_conv", cid=cid))
    return redirect(url_for("chat_conv", cid=convs[0]["id"]))

@app.route("/chat/<int:cid>")
def chat_conv(cid):
    if not logged_in():
        return redirect(url_for("auth"))
    user  = current_user()
    convs = get_conversations(user["id"])
    msgs  = get_messages(cid)
    return render_template("chat.html", user=user, convs=convs, active_cid=cid, msgs=msgs)

# ── Chat API ──────────────────────────────────────────────────────────────────
@app.route("/api/chat", methods=["POST"])
def api_chat():
    if not logged_in(): return jsonify({"error": "unauthorized"}), 401
    user = current_user()
    d    = request.json
    cid  = d.get("cid")
    msg  = d.get("message","").strip()
    if not msg: return jsonify({"error": "empty"}), 400

    # Save user message
    add_message(cid, "user", msg)

    # Auto-title on first message
    history = get_messages(cid)
    if len(history) == 1:
        auto_title(cid, user["id"], msg)

    # Build history for Groq (last 20 messages for context)
    groq_msgs = [{"role": m["role"], "content": m["content"]} for m in history[-20:]]

    try:
        resp  = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            max_tokens=512,
            messages=[{"role":"system","content":SYSTEM_PROMPT}] + groq_msgs
        )
        reply = resp.choices[0].message.content
    except Exception as e:
        reply = f"hey, something went wrong: {e}"

    add_message(cid, "assistant", reply)
    convs = get_conversations(user["id"])
    return jsonify({"reply": reply, "convs": convs})

# ── Conversation API ──────────────────────────────────────────────────────────
@app.route("/api/conversations/new", methods=["POST"])
def api_new_conv():
    if not logged_in(): return jsonify({"error":"unauthorized"}), 401
    user = current_user()
    cid  = new_conversation(user["id"])
    return jsonify({"cid": cid})

@app.route("/api/conversations/<int:cid>/rename", methods=["POST"])
def api_rename(cid):
    if not logged_in(): return jsonify({"error":"unauthorized"}), 401
    user  = current_user()
    title = request.json.get("title","").strip()
    if title:
        rename_conversation(cid, user["id"], title)
    return jsonify({"ok": True})

@app.route("/api/conversations/<int:cid>/delete", methods=["POST"])
def api_delete(cid):
    if not logged_in(): return jsonify({"error":"unauthorized"}), 401
    user  = current_user()
    delete_conversation(cid, user["id"])
    convs = get_conversations(user["id"])
    # Return next conversation to redirect to
    next_cid = convs[0]["id"] if convs else None
    return jsonify({"ok": True, "next_cid": next_cid})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host="0.0.0.0", port=port)