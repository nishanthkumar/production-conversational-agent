"""Chat API endpoints for the perfume finder agent."""

import json
import uuid
import logging

from flask import Blueprint, request, jsonify, Response, stream_with_context, current_app
from flask_login import current_user
from langchain_core.messages import HumanMessage, AIMessage

from ..models import db, ChatSession, ChatMessage
from .graph import get_agent

logger = logging.getLogger(__name__)
agent_bp = Blueprint("agent", __name__)


def _get_or_create_session(session_id: str | None, user_id: int | None):
    if session_id:
        sess = ChatSession.query.filter_by(session_id=session_id).first()
        if sess:
            return sess
    new_id = session_id or uuid.uuid4().hex
    sess = ChatSession(session_id=new_id, user_id=user_id)
    db.session.add(sess)
    db.session.commit()
    return sess


def _load_history(sess: ChatSession, limit: int = 20):
    msgs = (
        ChatMessage.query.filter_by(session_id=sess.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    msgs.reverse()
    history = []
    for m in msgs:
        if m.role == "user":
            history.append(HumanMessage(content=m.content))
        elif m.role == "assistant":
            history.append(AIMessage(content=m.content))
    return history


@agent_bp.route("/chat", methods=["POST"])
def chat():
    """Non-streaming chat endpoint."""
    data = request.get_json(force=True)
    message = data.get("message", "").strip()
    session_id = data.get("session_id")
    if not message:
        return jsonify({"error": "Empty message"}), 400

    user_id = current_user.id if current_user.is_authenticated else None
    sess = _get_or_create_session(session_id, user_id)

    # Save user message
    db.session.add(ChatMessage(session_id=sess.id, role="user", content=message))
    db.session.commit()

    # Build state
    history = _load_history(sess)
    state = {
        "messages": history,
        "user_id": user_id,
        "route": "",
    }

    # Run agent
    try:
        result = get_agent().invoke(state)
        ai_messages = [m for m in result["messages"] if isinstance(m, AIMessage) and m.content]
        if ai_messages:
            raw = ai_messages[-1].content
            if isinstance(raw, list):
                reply = "".join(
                    b.get("text", "") if isinstance(b, dict) else str(b) for b in raw
                )
            else:
                reply = str(raw)
        else:
            reply = "I'm sorry, I couldn't process that. Could you try again?"
    except Exception as e:
        logger.error("[Agent] Error: %s", e, exc_info=True)
        reply = "I'm having a moment — could you try that again?"

    # Save assistant reply
    db.session.add(ChatMessage(session_id=sess.id, role="assistant", content=reply))
    db.session.commit()

    return jsonify({
        "reply": reply,
        "session_id": sess.session_id,
    })


@agent_bp.route("/stream", methods=["POST"])
def stream():
    """Streaming chat endpoint using SSE."""
    data = request.get_json(force=True)
    message = data.get("message", "").strip()
    session_id = data.get("session_id")
    if not message:
        return jsonify({"error": "Empty message"}), 400

    user_id = current_user.id if current_user.is_authenticated else None
    sess = _get_or_create_session(session_id, user_id)

    db.session.add(ChatMessage(session_id=sess.id, role="user", content=message))
    db.session.commit()

    history = _load_history(sess)
    state = {
        "messages": history,
        "user_id": user_id,
        "route": "",
    }

    def generate():
        full_reply = ""
        try:
            for event in get_agent().stream(state, stream_mode="messages"):
                msg, metadata = event
                if isinstance(msg, AIMessage) and msg.content:
                    raw = msg.content
                    # Bedrock may return content as list of blocks
                    if isinstance(raw, list):
                        chunk = "".join(
                            b.get("text", "") if isinstance(b, dict) else str(b)
                            for b in raw
                        )
                    else:
                        chunk = str(raw)
                    if chunk:
                        full_reply += chunk
                        yield f"data: {json.dumps({'chunk': chunk})}\n\n"
        except Exception as e:
            logger.error("[Agent] Stream error: %s", e, exc_info=True)
            yield f"data: {json.dumps({'chunk': 'Sorry, something went wrong. Please try again.'})}\n\n"

        # Save full reply
        if full_reply:
            with current_app.app_context():
                db.session.add(ChatMessage(session_id=sess.id, role="assistant", content=full_reply))
                db.session.commit()

        yield f"data: {json.dumps({'done': True, 'session_id': sess.session_id})}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@agent_bp.route("/history/<session_id>")
def history(session_id):
    sess = ChatSession.query.filter_by(session_id=session_id).first()
    if not sess:
        return jsonify({"messages": []})
    msgs = (
        ChatMessage.query.filter_by(session_id=sess.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return jsonify({
        "messages": [
            {"role": m.role, "content": m.content, "timestamp": m.created_at.isoformat()}
            for m in msgs
        ]
    })
