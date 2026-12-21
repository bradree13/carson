from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from carson import mcp_server
from carson.db import init_db
from carson.schemas import SupplierProductPreview


def test_mcp_server_name_and_read_only_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "mcp_test.db"
    monkeypatch.setenv("CARSON_DB_PATH", str(db_file))
    monkeypatch.delenv("CARSON_MCP_ALLOW_WRITES", raising=False)
    monkeypatch.setattr(mcp_server, "_ALLOW_WRITES", False)
    init_db(db_file)

    assert mcp_server.mcp.name == "carson"

    # Read tool works in default read-only mode
    ov = mcp_server.brewery_overview()
    assert not ov.is_error
    data = json.loads(ov.content[0].text)
    assert data["server_mode"] == "read_only"
    assert [v["name"] for v in data["approved_vendors"]] == [
        "MoreBeer",
        "Williams Brewing",
        "Great Fermentations",
    ]

    # manage_approved_vendors(action='list') works in read-only mode
    listed = mcp_server.manage_approved_vendors(action="list")
    assert not listed.is_error

    # Write tool blocked server-side with actionable recovery error
    blocked = mcp_server.manage_approved_vendors(
        action="add",
        name="Northern Brewer",
        website_url="https://www.northernbrewer.com",
    )
    assert blocked.is_error
    assert "read-only" in blocked.content[0].text.lower()
    assert "--allow-writes" in blocked.content[0].text


@pytest.mark.asyncio
async def test_mcp_write_tools_and_pagination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "mcp_write_test.db"
    monkeypatch.setenv("CARSON_DB_PATH", str(db_file))
    monkeypatch.setenv("CARSON_MCP_ALLOW_WRITES", "1")
    init_db(db_file)

    # 1. Add a 4th approved vendor and promote to priority #1
    added = mcp_server.manage_approved_vendors(
        action="add",
        name="Yakima Valley Hops",
        website_url="https://yakimavalleyhops.com",
        platform_type="shopify",
    )
    assert not added.is_error
    yvh_id = json.loads(added.content[0].text)["vendor_id"]

    reordered = mcp_server.manage_approved_vendors(
        action="set_priority",
        vendor_id=yvh_id,
        priority_rank=1,
    )
    assert not reordered.is_error
    vlist = json.loads(reordered.content[0].text)["vendors"]
    assert vlist[0]["name"] == "Yakima Valley Hops"
    assert vlist[0]["priority_rank"] == 1

    # 2. Unapproved vendor URL returns actionable is_error=True
    bad = await mcp_server.add_inventory_from_vendor_url(url="https://example.com/hops")
    assert bad.is_error
    assert "approved vendor" in bad.content[0].text.lower()

    # 3. Approved vendor URL creates item (link-only Qty 0, blank location)
    fake = SupplierProductPreview(
        canonical_url="https://morebeer.com/products/2row-malt-briess-malting",
        supplier_name="MoreBeer",
        name="2-Row Malt - Briess Malting",
        category="fermentable",
        unit_kind="mass_g",
        manufacturer_brand="Briess",
        color_lovibond=1.8,
        potential_sg=1.037,
    )
    with patch("carson.mcp_server.fetch_supplier_product", new=AsyncMock(return_value=fake)):
        created = await mcp_server.add_inventory_from_vendor_url(
            url="https://morebeer.com/products/2row-malt-briess-malting?_pos=1",
        )
        assert not created.is_error
        c_data = json.loads(created.content[0].text)
        assert c_data["status"] == "created"
        assert c_data["color_lovibond"] == 1.8
        item_id = c_data["id"]

    # 4. Update stock (in lb) and freeform storage location
    upd = mcp_server.update_inventory_stock_and_location(
        item_id=item_id,
        quantity_mode="set",
        quantity_value=10.0,
        unit="lb",
        update_location=True,
        location_text="Garage Bin A",
        notes="Bought 10 lb bag",
    )
    assert not upd.is_error
    u_data = json.loads(upd.content[0].text)
    assert u_data["location"] == "Garage Bin A"
    assert "10.00 lb" in u_data["quantity"]

    # 5. Paginated search_inventory + get_inventory_item ledger verification
    found = mcp_server.search_inventory(query="Briess", limit=5, offset=0)
    assert not found.is_error
    f_data = json.loads(found.content[0].text)
    assert f_data["total"] == 1
    assert f_data["has_more"] is False

    detail = mcp_server.get_inventory_item(item_id=item_id)
    assert not detail.is_error
    d_data = json.loads(detail.content[0].text)
    assert len(d_data["recent_transactions"]) == 1
    assert d_data["recent_transactions"][0]["notes"] == "Bought 10 lb bag"


def test_mcp_stdio_handshake_clean_stdout_and_flat_schemas(tmp_path: Path):
    """Spawn real `carson-mcp` over stdio, verify clean JSON-RPC, server name 'carson', and zero anyOf/$ref schemas."""
    repo_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["CARSON_DB_PATH"] = str(tmp_path / "stdio_test.db")

    proc = subprocess.Popen(
        ["uv", "run", "carson-mcp"],
        cwd=str(repo_root),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert proc.stdin and proc.stdout

    def send(msg: dict) -> None:
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def recv() -> dict:
        line = proc.stdout.readline()
        assert line.strip(), "Expected JSON-RPC response line on stdout"
        return json.loads(line)

    try:
        send({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "pytest-client", "version": "1.0"},
            },
        })
        init_resp = recv()
        assert init_resp["id"] == 1
        assert init_resp["result"]["serverInfo"]["name"] == "carson"

        send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        list_resp = recv()
        assert list_resp["id"] == 2
        tools = list_resp["result"]["tools"]
        tool_names = {t["name"] for t in tools}
        assert len(tool_names) == 11
        assert "brewery_overview" in tool_names
        assert "add_inventory_from_vendor_url" in tool_names

        # Verify every tool schema is flat (no anyOf, oneOf, or $ref)
        for t in tools:
            schema_str = json.dumps(t["inputSchema"])
            assert '"anyOf"' not in schema_str, f"anyOf found in {t['name']}: {schema_str}"
            assert '"oneOf"' not in schema_str, f"oneOf found in {t['name']}: {schema_str}"
            assert '"$ref"' not in schema_str, f"$ref found in {t['name']}: {schema_str}"

        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "brewery_overview", "arguments": {}}})
        call_resp = recv()
        assert call_resp["id"] == 3
        assert call_resp["result"]["isError"] is False
        body = json.loads(call_resp["result"]["content"][0]["text"])
        assert body["server_mode"] == "read_only"
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)
