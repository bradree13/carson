from __future__ import annotations

import json
import os
import sqlite3
from typing import Any, AsyncIterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from carson.db import get_db, new_id, utc_now
from carson.engine.ask_carson import (
    AskCarsonExecutionError,
    AskCarsonUnavailableError,
    build_brewery_context_snapshot,
    get_context_counts,
    resolve_agy_binary,
    stream_ask_carson,
)
from carson.schemas import (
    ChatContextCounts,
    ChatMessageCreate,
    ChatMessageOut,
    ChatSessionCreate,
    ChatSessionDetailOut,
    ChatSessionSummaryOut,
    ChatSessionUpdate,
    ChatStatusOut,
    ChatTurnOut,
)

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])

DEFAULT_SESSION_TITLE = "New Conversation"


def _auto_title(question: str, max_len: int = 56) -> str:
    cleaned = " ".join(question.strip().split())
    if not cleaned:
        return DEFAULT_SESSION_TITLE
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[:max_len].rsplit(" ", 1)[0].strip()
    return (cut or cleaned[:max_len].strip()) + "…"


def _resolve_focus_name(
    conn: sqlite3.Connection, focus_source: str | None, focus_recipe_id: str | None
) -> str | None:
    if not focus_source or not focus_recipe_id:
        return None
    table = "recipes" if focus_source == "recipe" else "library_recipes"
    row = conn.execute(f"SELECT name FROM {table} WHERE id = ?", (focus_recipe_id,)).fetchone()
    return str(row["name"]) if row else None


def _validate_focus(
    conn: sqlite3.Connection, focus_source: str | None, focus_recipe_id: str | None
) -> tuple[str | None, str | None]:
    if not focus_source and not focus_recipe_id:
        return None, None
    if not focus_source or not focus_recipe_id:
        raise HTTPException(
            status_code=400,
            detail="focus_source and focus_recipe_id must both be provided together.",
        )
    name = _resolve_focus_name(conn, focus_source, focus_recipe_id)
    if name is None:
        raise HTTPException(status_code=404, detail="Focused recipe not found.")
    return focus_source, focus_recipe_id


def _row_to_message(row: sqlite3.Row) -> ChatMessageOut:
    ctx: dict[str, Any] | None = None
    if row["context_summary_json"]:
        try:
            ctx = json.loads(row["context_summary_json"])
        except Exception:
            ctx = None
    return ChatMessageOut(
        id=row["id"],
        session_id=row["session_id"],
        role=row["role"],
        content=row["content"],
        context_summary=ctx,
        created_at=row["created_at"],
    )


def _row_to_session_summary(conn: sqlite3.Connection, row: sqlite3.Row) -> ChatSessionSummaryOut:
    cnt_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM chat_messages WHERE session_id = ?", (row["id"],)
    ).fetchone()
    last_row = conn.execute(
        "SELECT content FROM chat_messages WHERE session_id = ? ORDER BY created_at DESC LIMIT 1",
        (row["id"],),
    ).fetchone()
    preview = ""
    if last_row and last_row["content"]:
        flat = " ".join(str(last_row["content"]).split())
        preview = flat[:110] + ("…" if len(flat) > 110 else "")
    return ChatSessionSummaryOut(
        id=row["id"],
        title=row["title"],
        agy_conversation_id=row["agy_conversation_id"],
        focus_source=row["focus_source"],
        focus_recipe_id=row["focus_recipe_id"],
        focus_recipe_name=_resolve_focus_name(conn, row["focus_source"], row["focus_recipe_id"]),
        message_count=int(cnt_row["cnt"]) if cnt_row else 0,
        last_message_preview=preview,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _load_session_or_404(conn: sqlite3.Connection, session_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return row


def _sse_frame(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/status", response_model=ChatStatusOut)
def get_chat_status() -> ChatStatusOut:
    agy_bin, err = resolve_agy_binary()
    with get_db() as conn:
        counts = get_context_counts(conn)
    return ChatStatusOut(
        available=agy_bin is not None,
        binary=agy_bin,
        model=(os.environ.get("CARSON_AGY_MODEL") or "").strip() or None,
        context_counts=ChatContextCounts(**counts),
        error=err,
    )


@router.get("/sessions", response_model=list[ChatSessionSummaryOut])
def list_chat_sessions() -> list[ChatSessionSummaryOut]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM chat_sessions ORDER BY updated_at DESC, created_at DESC LIMIT 50"
        ).fetchall()
        return [_row_to_session_summary(conn, r) for r in rows]


@router.post("/sessions", response_model=ChatSessionDetailOut, status_code=201)
def create_chat_session(payload: ChatSessionCreate | None = None) -> ChatSessionDetailOut:
    body = payload or ChatSessionCreate()
    now = utc_now()
    sid = new_id()
    title = (body.title or "").strip() or DEFAULT_SESSION_TITLE
    with get_db() as conn:
        focus_source, focus_recipe_id = _validate_focus(
            conn, body.focus_source, body.focus_recipe_id
        )
        conn.execute(
            """
            INSERT INTO chat_sessions (id, title, agy_conversation_id, focus_source, focus_recipe_id, created_at, updated_at)
            VALUES (?, ?, NULL, ?, ?, ?, ?)
            """,
            (sid, title, focus_source, focus_recipe_id, now, now),
        )
        row = _load_session_or_404(conn, sid)
        summary = _row_to_session_summary(conn, row)
        return ChatSessionDetailOut(**summary.model_dump(), messages=[])


@router.get("/sessions/{session_id}", response_model=ChatSessionDetailOut)
def get_chat_session(session_id: str) -> ChatSessionDetailOut:
    with get_db() as conn:
        row = _load_session_or_404(conn, session_id)
        summary = _row_to_session_summary(conn, row)
        msg_rows = conn.execute(
            "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        ).fetchall()
        return ChatSessionDetailOut(
            **summary.model_dump(),
            messages=[_row_to_message(m) for m in msg_rows],
        )


@router.patch("/sessions/{session_id}", response_model=ChatSessionSummaryOut)
def update_chat_session(session_id: str, payload: ChatSessionUpdate) -> ChatSessionSummaryOut:
    with get_db() as conn:
        row = _load_session_or_404(conn, session_id)
        title = row["title"]
        if payload.title is not None and payload.title.strip():
            title = payload.title.strip()[:120]

        focus_source = row["focus_source"]
        focus_recipe_id = row["focus_recipe_id"]
        if payload.clear_focus:
            focus_source = None
            focus_recipe_id = None
        elif payload.focus_source is not None or payload.focus_recipe_id is not None:
            focus_source, focus_recipe_id = _validate_focus(
                conn, payload.focus_source, payload.focus_recipe_id
            )

        now = utc_now()
        conn.execute(
            """
            UPDATE chat_sessions
            SET title = ?, focus_source = ?, focus_recipe_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (title, focus_source, focus_recipe_id, now, session_id),
        )
        updated = _load_session_or_404(conn, session_id)
        return _row_to_session_summary(conn, updated)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_chat_session(session_id: str) -> None:
    with get_db() as conn:
        _load_session_or_404(conn, session_id)
        conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))


def _prepare_turn(
    session_id: str, payload: ChatMessageCreate
) -> tuple[ChatMessageOut, list[dict[str, str]], str | None, str, dict[str, Any]]:
    """Persist the user message, update session title/focus if needed, and build live brewery context."""
    question = payload.content.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    with get_db() as conn:
        session_row = _load_session_or_404(conn, session_id)
        prior_rows = conn.execute(
            "SELECT role, content FROM chat_messages WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        ).fetchall()
        prior_messages = [{"role": str(r["role"]), "content": str(r["content"])} for r in prior_rows]

        focus_source = session_row["focus_source"]
        focus_recipe_id = session_row["focus_recipe_id"]
        if payload.focus_source is not None or payload.focus_recipe_id is not None:
            focus_source, focus_recipe_id = _validate_focus(
                conn, payload.focus_source, payload.focus_recipe_id
            )

        title = session_row["title"]
        if title == DEFAULT_SESSION_TITLE and not prior_messages:
            title = _auto_title(question)

        ctx = build_brewery_context_snapshot(
            conn,
            user_question=question,
            focus_source=focus_source,
            focus_recipe_id=focus_recipe_id,
        )
        context_summary = {
            **ctx.counts,
            "focus_label": ctx.focus_label,
        }

        now = utc_now()
        user_msg_id = new_id()
        conn.execute(
            """
            INSERT INTO chat_messages (id, session_id, role, content, context_summary_json, created_at)
            VALUES (?, ?, 'user', ?, ?, ?)
            """,
            (user_msg_id, session_id, question, json.dumps(context_summary), now),
        )
        conn.execute(
            """
            UPDATE chat_sessions
            SET title = ?, focus_source = ?, focus_recipe_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (title, focus_source, focus_recipe_id, now, session_id),
        )
        user_row = conn.execute(
            "SELECT * FROM chat_messages WHERE id = ?", (user_msg_id,)
        ).fetchone()
        user_msg = _row_to_message(user_row)
        agy_cid = session_row["agy_conversation_id"]

    return user_msg, prior_messages, agy_cid, ctx.text, context_summary


def _save_assistant_reply(
    session_id: str,
    reply_text: str,
    agy_conversation_id: str | None,
    context_summary: dict[str, Any],
    duration_seconds: float | None,
) -> tuple[ChatSessionSummaryOut, ChatMessageOut]:
    now = utc_now()
    asst_id = new_id()
    meta = {**context_summary}
    if duration_seconds is not None:
        meta["duration_seconds"] = duration_seconds
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO chat_messages (id, session_id, role, content, context_summary_json, created_at)
            VALUES (?, ?, 'assistant', ?, ?, ?)
            """,
            (asst_id, session_id, reply_text, json.dumps(meta), now),
        )
        conn.execute(
            """
            UPDATE chat_sessions
            SET agy_conversation_id = COALESCE(?, agy_conversation_id), updated_at = ?
            WHERE id = ?
            """,
            (agy_conversation_id, now, session_id),
        )
        srow = _load_session_or_404(conn, session_id)
        arow = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (asst_id,)).fetchone()
        return _row_to_session_summary(conn, srow), _row_to_message(arow)


@router.post("/sessions/{session_id}/messages", response_model=ChatTurnOut)
async def send_chat_message(session_id: str, payload: ChatMessageCreate) -> ChatTurnOut:
    agy_bin, err = resolve_agy_binary()
    if not agy_bin:
        raise HTTPException(status_code=503, detail=err or "Antigravity CLI ('agy') is unavailable.")

    user_msg, prior_messages, agy_cid, ctx_text, context_summary = _prepare_turn(
        session_id, payload
    )

    reply_text = ""
    new_cid = agy_cid
    duration_seconds: float | None = None

    try:
        async for ev, data in stream_ask_carson(
            question=user_msg.content,
            context_text=ctx_text,
            prior_messages=prior_messages,
            agy_conversation_id=agy_cid,
        ):
            if ev == "init" and isinstance(data, str):
                new_cid = data
            elif ev == "result" and isinstance(data, dict):
                reply_text = str(data.get("response") or "")
                if data.get("conversation_id"):
                    new_cid = str(data["conversation_id"])
                if data.get("duration_seconds") is not None:
                    duration_seconds = float(data["duration_seconds"])
    except AskCarsonUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AskCarsonExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    session_summary, asst_msg = _save_assistant_reply(
        session_id=session_id,
        reply_text=reply_text,
        agy_conversation_id=new_cid,
        context_summary=context_summary,
        duration_seconds=duration_seconds,
    )
    return ChatTurnOut(
        session=session_summary,
        user_message=user_msg,
        assistant_message=asst_msg,
        duration_seconds=duration_seconds,
    )


@router.post("/sessions/{session_id}/messages/stream")
async def stream_chat_message(session_id: str, payload: ChatMessageCreate) -> StreamingResponse:
    agy_bin, err = resolve_agy_binary()
    if not agy_bin:
        raise HTTPException(status_code=503, detail=err or "Antigravity CLI ('agy') is unavailable.")

    user_msg, prior_messages, agy_cid, ctx_text, context_summary = _prepare_turn(
        session_id, payload
    )

    async def _event_stream() -> AsyncIterator[str]:
        yield _sse_frame(
            "start",
            {
                "session_id": session_id,
                "user_message": user_msg.model_dump(),
                "context_summary": context_summary,
            },
        )
        new_cid = agy_cid
        reply_text = ""
        duration_seconds: float | None = None
        try:
            async for ev, data in stream_ask_carson(
                question=user_msg.content,
                context_text=ctx_text,
                prior_messages=prior_messages,
                agy_conversation_id=agy_cid,
            ):
                if ev == "init" and isinstance(data, str):
                    new_cid = data
                elif ev == "delta" and isinstance(data, str):
                    yield _sse_frame("delta", {"text": data})
                elif ev == "result" and isinstance(data, dict):
                    reply_text = str(data.get("response") or "")
                    if data.get("conversation_id"):
                        new_cid = str(data["conversation_id"])
                    if data.get("duration_seconds") is not None:
                        duration_seconds = float(data["duration_seconds"])
        except (AskCarsonUnavailableError, AskCarsonExecutionError) as exc:
            yield _sse_frame("error", {"detail": str(exc)})
            return
        except Exception as exc:
            yield _sse_frame("error", {"detail": f"Unexpected error: {exc}"})
            return

        session_summary, asst_msg = _save_assistant_reply(
            session_id=session_id,
            reply_text=reply_text,
            agy_conversation_id=new_cid,
            context_summary=context_summary,
            duration_seconds=duration_seconds,
        )
        yield _sse_frame(
            "done",
            {
                "session": session_summary.model_dump(),
                "user_message": user_msg.model_dump(),
                "assistant_message": asst_msg.model_dump(),
                "duration_seconds": duration_seconds,
            },
        )

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
