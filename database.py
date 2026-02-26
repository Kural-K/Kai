"""
database.py — Supabase backend for Kai
"""
import hashlib
import re
from supabase import create_client, Client
from datetime import datetime, timezone

import os
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://qzwpcfjxloszdtgvmpso.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
def get_sb() -> Client:
    return create_client(SUPABASE_URL, SUPABASE_KEY)

# ── Helpers ───────────────────────────────────────────────────────────────────
def hash_pw(pw):
    return hashlib.sha256(f"kai_salt_2024{pw}".encode()).hexdigest()

def valid_email(e):
    return bool(re.match(r"^[\w\.-]+@[\w\.-]+\.\w{2,}$", e))

def init_db():
    pass  # No-op — Supabase tables created via SQL editor

# ── User ops ──────────────────────────────────────────────────────────────────
def register(username, email, password):
    username = username.strip().lower()
    email    = email.strip().lower()
    if len(username) < 3:      return False, "Username must be at least 3 characters."
    if not valid_email(email): return False, "Invalid email address."
    if len(password) < 6:      return False, "Password must be at least 6 characters."
    sb = get_sb()
    if sb.table("users").select("id").eq("username", username).execute().data:
        return False, "Username already taken."
    if sb.table("users").select("id").eq("email", email).execute().data:
        return False, "Email already registered."
    result = sb.table("users").insert({
        "username": username, "email": email, "password": hash_pw(password)
    }).execute()
    return (True, "Account created!") if result.data else (False, "Registration failed.")

def login(username, password):
    username = username.strip().lower()
    sb       = get_sb()
    result   = sb.table("users").select("id,username,email") \
                 .eq("username", username).eq("password", hash_pw(password)).execute()
    if result.data:
        return True, result.data[0]
    return False, None

# ── Conversation ops ──────────────────────────────────────────────────────────
def get_conversations(user_id):
    sb     = get_sb()
    result = sb.table("conversations").select("id,title,updated_at") \
               .eq("user_id", user_id).order("updated_at", desc=True).execute()
    return [{"id": r["id"], "title": r["title"], "updated": r["updated_at"]} for r in (result.data or [])]

def new_conversation(user_id, title="New conversation"):
    sb     = get_sb()
    result = sb.table("conversations").insert({"user_id": user_id, "title": title}).execute()
    return result.data[0]["id"] if result.data else None

def rename_conversation(cid, user_id, title):
    sb = get_sb()
    sb.table("conversations").update({"title": title.strip()[:60]}) \
      .eq("id", cid).eq("user_id", user_id).execute()

def delete_conversation(cid, user_id):
    sb = get_sb()
    sb.table("conversations").delete().eq("id", cid).eq("user_id", user_id).execute()

def touch_conversation(cid):
    sb = get_sb()
    sb.table("conversations").update({"updated_at": datetime.now(timezone.utc).isoformat()}) \
      .eq("id", cid).execute()

# ── Message ops ───────────────────────────────────────────────────────────────
def get_messages(cid):
    sb     = get_sb()
    result = sb.table("messages").select("role,content,created_at") \
               .eq("conversation_id", cid).order("id", desc=False).execute()
    return [{"role": r["role"], "content": r["content"], "created": r["created_at"]} for r in (result.data or [])]

def add_message(cid, role, content):
    sb = get_sb()
    sb.table("messages").insert({
        "conversation_id": cid, "role": role, "content": content
    }).execute()
    touch_conversation(cid)

def auto_title(cid, user_id, first_msg):
    title = first_msg[:45] + ("…" if len(first_msg) > 45 else "")
    rename_conversation(cid, user_id, title)