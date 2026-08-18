"""Standalone Chat System: per-match rooms, nickname sessions (no Telegram required), memory buffer, spam filtering."""
import html
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from core.database import get_conn

router = APIRouter(prefix="/api/chat")

_buffers: dict[str, deque] = {}
_write_queue: list = []
_lock = threading.Lock()
_typing: dict[str, dict] = defaultdict(dict)  # room -> {nickname: expire_ts}
_rate_log: dict[str, list] = defaultdict(list)  # session_id -> [timestamps]

BUFFER_SIZE = 200
FLUSH_INTERVAL = 2.0
SPAM_THRESHOLD = 25  # msgs in 60s
SPAM_WINDOW = 60

# Palette for user avatar colors
AVATAR_COLORS = [
    "#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6",
    "#EC4899", "#14B8A6", "#F97316", "#6366F1", "#06B6D4"
]

_BANNED_WORDS = {"fuck", "shit", "nigger", "faggot", "retard", "cunt", "bitch", "asshole", "dick", "pussy"}


def _moderate(msg: str) -> str:
    words = msg.split()
    return " ".join("***" if w.lower().strip(".,!?") in _BANNED_WORDS else w for w in words)


def _get_buffer(room: str) -> deque:
    if room not in _buffers:
        _buffers[room] = deque(maxlen=BUFFER_SIZE)
    return _buffers[room]


def _flush():
    """Background thread: batch-write queued messages to DB."""
    while True:
        time.sleep(FLUSH_INTERVAL)
        with _lock:
            batch = list(_write_queue)
            _write_queue.clear()
        if batch:
            try:
                conn = get_conn()
                conn.executemany(
                    "INSERT INTO chat_messages (room, session_id, nickname, avatar_color, message, reply_to_id, is_system) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    batch,
                )
                conn.commit()
                conn.close()
            except Exception:
                pass


_flush_thread = threading.Thread(target=_flush, daemon=True)
_flush_thread.start()


def _is_spam(session_id: str) -> bool:
    now = time.time()
    log = _rate_log[session_id]
    _rate_log[session_id] = [t for t in log if now - t < SPAM_WINDOW]
    return len(_rate_log[session_id]) >= SPAM_THRESHOLD


# ─── Models ────────────────────────────────────────────────
class JoinBody(BaseModel):
    nickname: str


class SendMessageBody(BaseModel):
    room: str = "global"
    message: str
    reply_to_id: int | None = None


class ReactBody(BaseModel):
    message_id: int
    emoji: str


# ─── Endpoints ─────────────────────────────────────────────
@router.post("/join")
def join_chat(body: JoinBody):
    """Create or resume an anonymous nickname session (no login or password needed)."""
    nick = body.nickname.strip()
    if not nick or len(nick) < 2 or len(nick) > 24:
        raise HTTPException(400, "Nickname must be between 2 and 24 characters")

    # Sanitize nickname
    nick = html.escape(nick)

    session_id = secrets.token_hex(16)
    color = AVATAR_COLORS[hash(nick) % len(AVATAR_COLORS)]

    conn = get_conn()
    conn.execute(
        "INSERT INTO chat_sessions (session_id, nickname, avatar_color) VALUES (?, ?, ?)",
        (session_id, nick, color),
    )
    conn.commit()
    conn.close()

    return {
        "ok": True,
        "session_id": session_id,
        "nickname": nick,
        "avatar_color": color,
    }


def _get_session_user(session_id: str | None) -> dict:
    if not session_id:
        raise HTTPException(401, "Please choose a nickname to join the chat")
    conn = get_conn()
    row = conn.execute("SELECT * FROM chat_sessions WHERE session_id=?", (session_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(401, "Session expired, please pick a nickname again")
    return dict(row)


@router.get("/messages")
def get_messages(room: str = "global", after_id: int = 0, limit: int = 50):
    """Poll for messages in a match room."""
    buf = _get_buffer(room)

    if buf and after_id > 0:
        msgs = [m for m in buf if m["id"] > after_id]
        if msgs:
            return msgs[-limit:]

    conn = get_conn()
    if after_id > 0:
        rows = conn.execute(
            "SELECT id, room, session_id, nickname, avatar_color, message, reply_to_id, reactions, is_system, created_at "
            "FROM chat_messages WHERE room=? AND id>? ORDER BY id ASC LIMIT ?",
            (room, after_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, room, session_id, nickname, avatar_color, message, reply_to_id, reactions, is_system, created_at "
            "FROM chat_messages WHERE room=? ORDER BY id DESC LIMIT ?",
            (room, limit),
        ).fetchall()
        rows = list(reversed(rows))
    conn.close()
    return [dict(r) for r in rows]


@router.post("/send")
def send_message(body: SendMessageBody, x_session_id: str | None = Header(None)):
    """Send a chat message using the session token."""
    user = _get_session_user(x_session_id)
    session_id = user["session_id"]
    nickname = user["nickname"]
    avatar_color = user["avatar_color"]

    msg = body.message.strip()
    if not msg or len(msg) > 400:
        raise HTTPException(400, "Message must be 1-400 characters")

    if _is_spam(session_id):
        return {"ok": True, "id": 0}

    _rate_log[session_id].append(time.time())

    # Escape HTML to eliminate XSS
    msg = html.escape(msg)
    # Keyword moderation
    msg = _moderate(msg)

    buf = _get_buffer(body.room)
    next_id = (buf[-1]["id"] + 1) if buf else 1

    msg_obj = {
        "id": next_id,
        "room": body.room,
        "session_id": session_id,
        "nickname": nickname,
        "avatar_color": avatar_color,
        "message": msg,
        "reply_to_id": body.reply_to_id,
        "reactions": "{}",
        "is_system": 0,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }

    buf.append(msg_obj)

    with _lock:
        _write_queue.append((
            body.room, session_id, nickname, avatar_color,
            msg, body.reply_to_id, 0,
        ))

    return {"ok": True, "id": next_id}


@router.post("/react")
def react_message(body: ReactBody, x_session_id: str | None = Header(None)):
    """Add a reaction to a message."""
    _get_session_user(x_session_id)
    allowed = {"🔥", "⚽", "👏", "😮", "❤️", "🎯", "👑"}
    if body.emoji not in allowed:
        raise HTTPException(400, "Invalid emoji")

    conn = get_conn()
    row = conn.execute("SELECT reactions FROM chat_messages WHERE id=?", (body.message_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Message not found")

    reactions = json.loads(row["reactions"] or "{}")
    reactions[body.emoji] = reactions.get(body.emoji, 0) + 1
    conn.execute("UPDATE chat_messages SET reactions=? WHERE id=?", (json.dumps(reactions), body.message_id))
    conn.commit()
    conn.close()
    return {"ok": True, "reactions": reactions}


@router.post("/typing")
def set_typing(room: str = "global", x_session_id: str | None = Header(None)):
    """Mark user as typing in room."""
    user = _get_session_user(x_session_id)
    _typing[room][user["nickname"]] = time.time() + 3
    return {"ok": True}


@router.get("/typing")
def get_typing(room: str = "global"):
    """Get list of users currently typing."""
    now = time.time()
    active = [name for name, exp in _typing.get(room, {}).items() if exp > now]
    return {"users": active}
