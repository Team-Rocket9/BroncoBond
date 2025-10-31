from flask import request
from flask_socketio import emit, join_room, leave_room
from datetime import datetime, timezone
import helpers
import database

# ---------------------------------------------------------------------
# Socket.IO Events — standardized on 'user'; epoch-ms timestamps
# ---------------------------------------------------------------------
def emit_history(room):
    try:
        history = list(database.messages.find({"room": room}).sort("timestamp", -1).limit(50))
        history.reverse()
        out = []
        for m in history:
            kind = m.get("type", "chat")  # "status" for system rows, default "chat"
            out.append({
                "kind": kind,
                "user": m.get("user") or m.get("username") or "",
                "room": m.get("room"),
                "msg":  m.get("msg") or "",
                "timestamp": helpers.to_epoch_ms(m.get("timestamp"))
            })
        emit("history", out, to=request.sid)
    except Exception:
        emit("history", [], to=request.sid)

def register_socket_handlers(socketio, presence):
    @socketio.on("join")
    def handle_join(data):
        try:
            room = (data.get("room") or "").strip()
            user = (data.get("user") or "").strip()
            if not room or not user:
                emit("error", {"msg": "Missing room or user"}, to=request.sid)
                return

            join_room(room) 
            presence[request.sid] = {"user": user, "room": room}
            emit_history(room)
            emit("status", {"msg": f"{user} has joined the chat."}, room=room)
        except Exception as e:
            print(f"[SOCKET ERROR] Join failed: {e}")
            emit("error", {"msg": "Failed to join room"}, to=request.sid)

    @socketio.on("leave")
    def handle_leave(data):
        try:
            room = (data.get("room") or "").strip()
            user = (data.get("user") or "").strip()
            if not room or not user:
                return
            presence.pop(request.sid, None)
            leave_room(room)
            emit("status", {"msg": f"{user} has left the chat."}, room=room, include_self=False)
        except Exception as e:
            print(f"[SOCKET ERROR] Leave failed: {e}")

    @socketio.on("disconnect")
    def handle_disconnect():
        info = presence.pop(request.sid, None)
        if info:
            emit("status", {"msg": f"{info['user']} has left the chat."},
                room=info["room"], include_self=False)

    @socketio.on("chat message")
    def handle_chat_message(data):
        try:
            user = helpers.get_user_from_data(data)
            room = (data.get("room") or "").strip()
            msg  = (data.get("msg") or "").strip()
            if not all([user, room, msg]):
                emit("error", {"msg": "Missing required message data"}, to=request.sid)
                return

            # Persist; keep datetime in DB for nice sorting/indexing
            now_dt = datetime.now(timezone.utc)
            database.messages.insert_one({
                "user": user, 
                "room": room,
                "msg":  msg,
                "timestamp": now_dt
            })

            # Broadcast normalized payload with epoch-ms for JS Date()
            emit("chat message", {
                "user": user,
                "msg":  msg,
                "timestamp": helpers.to_epoch_ms(now_dt)
            }, room=room)
        except Exception as e:
            pass