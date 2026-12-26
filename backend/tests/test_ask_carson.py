from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from carson.db import get_db
from carson.engine.ask_carson import (
    AskCarsonExecutionError,
    build_brewery_context_snapshot,
    stream_ask_carson,
)


def _seed_brewery_data(client: TestClient) -> dict[str, str]:
    inv1 = client.post(
        "/api/v1/inventory",
        json={
            "name": "Maris Otter Malt",
            "category": "fermentable",
            "quantity": 9071.85,  # 20 lb
            "unit_kind": "mass_g",
            "color_lovibond": 2.7,
            "location_text": "Bin B1",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/maris-otter",
            "maltster": "Thomas Fawcett",
        },
    )
    assert inv1.status_code == 201
    inv1_id = inv1.json()["id"]

    inv2 = client.post(
        "/api/v1/inventory",
        json={
            "name": "Centennial Hops",
            "category": "hop",
            "quantity": 113.4,  # 4 oz
            "unit_kind": "mass_g",
            "alpha_acid_pct": 10.2,
            "hop_form": "pellet",
            "location_text": "Freezer Drawer 2",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/centennial-hops",
        },
    )
    assert inv2.status_code == 201

    inv3 = client.post(
        "/api/v1/inventory",
        json={
            "name": "Cascade Hops",
            "category": "hop",
            "quantity": 0.0,
            "unit_kind": "mass_g",
            "alpha_acid_pct": 6.0,
            "hop_form": "pellet",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/cascade-hops",
        },
    )
    assert inv3.status_code == 201

    rec = client.post(
        "/api/v1/recipes",
        json={
            "name": "Sierra Trail Pale Ale",
            "style_name": "American Pale Ale",
            "batch_size_ml": 18927.06,
            "boil_time_min": 60,
            "efficiency_pct": 75.0,
            "recipe_spec": {
                "batch_size_ml": 18927.06,
                "boil_time_min": 60,
                "efficiency_pct": 75.0,
                "fermentables": [
                    {
                        "name": "Maris Otter Malt",
                        "inventory_item_id": inv1_id,
                        "amount_g": 4535.92,
                        "color_lovibond": 2.7,
                        "potential_sg": 1.037,
                    }
                ],
                "hops": [
                    {
                        "name": "Cascade Hops",
                        "amount_g": 56.7,
                        "alpha_acid_pct": 6.0,
                        "use": "boil",
                        "time_min": 15,
                    }
                ],
                "yeasts": [{"name": "SafAle US-05", "amount": 1, "unit": "pkg"}],
                "miscs": [],
                "mash_steps": [{"name": "Saccharification", "temp_c": 66.7, "duration_min": 60}],
                "fermentation_steps": [{"name": "Primary", "temp_c": 19.4, "duration_days": 14}],
            },
            "notes": "House pale ale",
        },
    )
    assert rec.status_code == 201
    recipe_id = rec.json()["id"]

    lib = client.post(
        "/api/v1/library",
        json={
            "name": "Carson Pass Porter",
            "style_name": "American Porter",
            "source_type": "aha",
            "batch_size_ml": 18927.06,
            "boil_time_min": 60,
            "efficiency_pct": 72.0,
            "recipe_spec": {
                "batch_size_ml": 18927.06,
                "boil_time_min": 60,
                "efficiency_pct": 72.0,
                "fermentables": [
                    {"name": "Maris Otter Malt", "amount_g": 4535.92, "color_lovibond": 2.7},
                    {"name": "Chocolate Malt", "amount_g": 340.0, "color_lovibond": 350.0},
                ],
                "hops": [{"name": "Northern Brewer", "amount_g": 28.35, "alpha_acid_pct": 8.5, "use": "boil", "time_min": 60}],
                "yeasts": [{"name": "WLP001", "amount": 1, "unit": "pkg"}],
                "miscs": [],
                "mash_steps": [],
                "fermentation_steps": [],
            },
        },
    )
    assert lib.status_code == 201
    library_id = lib.json()["id"]

    return {"recipe_id": recipe_id, "library_id": library_id, "inv1_id": inv1_id}


def test_chat_status_and_context_snapshot(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    ids = _seed_brewery_data(client)

    monkeypatch.setenv("CARSON_DISABLE_AGY", "1")
    r_disabled = client.get("/api/v1/chat/status")
    assert r_disabled.status_code == 200
    body = r_disabled.json()
    assert body["available"] is False
    assert body["context_counts"] == {
        "recipes": 1,
        "inventory": 3,
        "library": 1,
        "active_batches": 0,
    }

    with get_db() as conn:
        snap = build_brewery_context_snapshot(
            conn,
            user_question="What can I use instead of Cascade Hops?",
            focus_source="recipe",
            focus_recipe_id=ids["recipe_id"],
        )
    assert "FOCUSED RECIPE (My Recipes): Sierra Trail Pale Ale" in snap.text
    assert "[IN STOCK: 20 lb @ Bin B1]" in snap.text
    assert "[OUT OF STOCK: 0 oz]" in snap.text
    assert "Centennial Hops — On hand: 4 oz | 10.2% AA, pellet, Loc: Freezer Drawer 2" in snap.text
    assert "=== MY RECIPES (1) ===" in snap.text
    assert "=== RECIPE LIBRARY (1) ===" in snap.text
    assert "Carson Pass Porter [aha]" in snap.text


def test_chat_sessions_and_sync_message_turn(client: TestClient):
    ids = _seed_brewery_data(client)

    # Create session focused on Sierra Trail Pale Ale
    created = client.post(
        "/api/v1/chat/sessions",
        json={"focus_source": "recipe", "focus_recipe_id": ids["recipe_id"]},
    )
    assert created.status_code == 201
    session = created.json()
    sid = session["id"]
    assert session["title"] == "New Conversation"
    assert session["focus_recipe_name"] == "Sierra Trail Pale Ale"

    captured_calls: list[dict[str, Any]] = []

    async def fake_stream_ask_carson(**kwargs):
        captured_calls.append(kwargs)
        yield ("init", "agy-conv-123")
        yield ("delta", "You are out of Cascade Hops, ")
        yield ("delta", "so use 1.2 oz of your Centennial Hops (10.2% AA) from Freezer Drawer 2.")
        yield (
            "result",
            {
                "response": "You are out of Cascade Hops, so use 1.2 oz of your Centennial Hops (10.2% AA) from Freezer Drawer 2.",
                "conversation_id": "agy-conv-123",
                "duration_seconds": 1.42,
            },
        )

    with (
        patch("carson.routers.chat.resolve_agy_binary", return_value=("/usr/local/bin/agy", None)),
        patch("carson.routers.chat.stream_ask_carson", side_effect=fake_stream_ask_carson),
    ):
        resp = client.post(
            f"/api/v1/chat/sessions/{sid}/messages",
            json={"content": "I am out of Cascade in my Pale Ale, what substitute do I have?"},
        )
        assert resp.status_code == 200
        turn = resp.json()
        assert turn["session"]["agy_conversation_id"] == "agy-conv-123"
        assert turn["session"]["title"].startswith("I am out of Cascade")
        assert "Centennial Hops" in turn["assistant_message"]["content"]
        assert turn["duration_seconds"] == 1.42

        # Verify context sent to Antigravity included recipes, inventory, and library
        assert len(captured_calls) == 1
        ctx_sent = captured_calls[0]["context_text"]
        assert "Sierra Trail Pale Ale" in ctx_sent
        assert "Centennial Hops" in ctx_sent
        assert "Carson Pass Porter" in ctx_sent

        # Follow-up turn passes stored agy_conversation_id
        resp2 = client.post(
            f"/api/v1/chat/sessions/{sid}/messages",
            json={"content": "Should I adjust boil time?"},
        )
        assert resp2.status_code == 200
        assert captured_calls[1]["agy_conversation_id"] == "agy-conv-123"

    detail = client.get(f"/api/v1/chat/sessions/{sid}").json()
    assert len(detail["messages"]) == 4
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]

    # Update title and clear focus
    patched = client.patch(
        f"/api/v1/chat/sessions/{sid}",
        json={"title": "Pale Ale Hop Swap", "clear_focus": True},
    )
    assert patched.status_code == 200
    assert patched.json()["title"] == "Pale Ale Hop Swap"
    assert patched.json()["focus_recipe_id"] is None

    # Delete session
    deleted = client.delete(f"/api/v1/chat/sessions/{sid}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/chat/sessions/{sid}").status_code == 404


def test_chat_streaming_sse_endpoint(client: TestClient):
    _seed_brewery_data(client)
    sid = client.post("/api/v1/chat/sessions", json={}).json()["id"]

    async def fake_stream_ask_carson(**_kwargs):
        yield ("init", "agy-stream-99")
        yield ("delta", "Try brewing ")
        yield ("delta", "Sierra Trail Pale Ale.")
        yield (
            "result",
            {
                "response": "Try brewing Sierra Trail Pale Ale.",
                "conversation_id": "agy-stream-99",
                "duration_seconds": 0.88,
            },
        )

    with (
        patch("carson.routers.chat.resolve_agy_binary", return_value=("/usr/local/bin/agy", None)),
        patch("carson.routers.chat.stream_ask_carson", side_effect=fake_stream_ask_carson),
    ):
        with client.stream(
            "POST",
            f"/api/v1/chat/sessions/{sid}/messages/stream",
            json={"content": "What should I brew?"},
        ) as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers["content-type"]
            raw_body = "".join(resp.iter_text())

    events: list[tuple[str, dict[str, Any]]] = []
    for block in raw_body.strip().split("\n\n"):
        ev_name = ""
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event: "):
                ev_name = line[7:].strip()
            elif line.startswith("data: "):
                data_line = line[6:].strip()
        if ev_name and data_line:
            events.append((ev_name, json.loads(data_line)))

    event_names = [e[0] for e in events]
    assert event_names[0] == "start"
    assert event_names.count("delta") == 2
    assert event_names[-1] == "done"
    done_payload = events[-1][1]
    assert done_payload["assistant_message"]["content"] == "Try brewing Sierra Trail Pale Ale."
    assert done_payload["session"]["agy_conversation_id"] == "agy-stream-99"

    # Verify persisted
    detail = client.get(f"/api/v1/chat/sessions/{sid}").json()
    assert len(detail["messages"]) == 2


@pytest.mark.asyncio
async def test_stream_ask_carson_falls_back_when_resume_fails():
    calls: list[dict[str, Any]] = []

    async def fake_run_once(**kwargs):
        calls.append(kwargs)
        if kwargs.get("conversation_id"):
            raise AskCarsonExecutionError("conversation not found")
        yield ("init", "fresh-cid-456")
        yield ("delta", "Recovered cleanly.")
        yield (
            "result",
            {"response": "Recovered cleanly.", "conversation_id": "fresh-cid-456", "duration_seconds": 0.5},
        )

    with (
        patch("carson.engine.ask_carson.resolve_agy_binary", return_value=("/usr/local/bin/agy", None)),
        patch("carson.engine.ask_carson._run_agy_stream_once", side_effect=fake_run_once),
    ):
        collected = []
        async for ev, data in stream_ask_carson(
            question="And what about yeast?",
            context_text="=== INVENTORY ===\n- SafAle US-05",
            prior_messages=[{"role": "user", "content": "Hop swap?"}, {"role": "assistant", "content": "Use Centennial."}],
            agy_conversation_id="stale-cid",
        ):
            collected.append((ev, data))

    assert len(calls) == 2
    assert calls[0]["conversation_id"] == "stale-cid"
    assert calls[1]["conversation_id"] is None
    assert "PRIOR CONVERSATION IN THIS CHAT" in calls[1]["prompt"]
    assert "Use Centennial." in calls[1]["prompt"]
    assert collected[-1][0] == "result"
    assert collected[-1][1]["conversation_id"] == "fresh-cid-456"
