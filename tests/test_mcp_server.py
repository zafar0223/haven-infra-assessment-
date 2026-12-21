"""Unit and stdio protocol tests for the Haven MCP server."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_server import server


ROOT = Path(__file__).resolve().parents[1]

EXPECTED = sorted([
    "aws_s3_bucket.listing_media",
    "aws_lambda_function.mls_feed_sync",
    "aws_s3_bucket.scratch",
])


def test_original():
    expected = {
        "missing_addresses": EXPECTED,
        "count": 3,
        "passed": False,
    }

    assert server.check_plan("fixtures/plan.json") == expected

    assert server.check_plan("plan.json") == expected

    assert (
        server.check_plan("plan.json")
        == server.check_plan("plan.json")
    )


@pytest.mark.parametrize(
    "path",
    [
        "../plan.json",
        "/etc/passwd",
        "fixtures/../plan.json",
        "a.txt",
        "",
        "fixtures/sub/plan.json",
        "missing.json",
    ],
)
def test_rejected_paths(path):
    with pytest.raises(ValueError):
        server.check_plan(path)


def test_invalid_and_clean(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "FIXTURES", tmp_path)

    path = tmp_path / "plan.json"

    for value in (
        "not json",
        "{}",
        '{"resource_changes":[{}]}',
    ):
        path.write_text(value)

        with pytest.raises(ValueError):
            server.check_plan("plan.json")

    path.write_text(
        json.dumps({"resource_changes": []})
    )

    assert server.check_plan("plan.json") == {
        "missing_addresses": [],
        "count": 0,
        "passed": True,
    }

    monkeypatch.setattr(server, "MAX_BYTES", 1)

    with pytest.raises(ValueError):
        server.check_plan("plan.json")


def test_symlink(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "FIXTURES", tmp_path)

    (tmp_path / "link.json").symlink_to(
        ROOT / "fixtures/plan.json"
    )

    with pytest.raises(ValueError):
        server.check_plan("link.json")


def test_stdio_protocol():
    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server"],
            cwd=str(ROOT),
        )

        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:

                # Establish a real MCP protocol session.
                await session.initialize()

                # Verify exactly one tool is exposed.
                tools = await session.list_tools()

                assert [
                    tool.name for tool in tools.tools
                ] == ["check_plan"]

                # Execute the tool through the protocol.
                result = await session.call_tool(
                    "check_plan",
                    {"plan_path": "plan.json"},
                )

                assert not result.isError

                payload = (
                    result.structuredContent
                    or json.loads(result.content[0].text)
                )

                assert payload["missing_addresses"] == EXPECTED

                # Verify protocol-level input rejection.
                for args in (
                    {"plan_path": "../plan.json"},
                    {},
                ):
                    result = await session.call_tool(
                        "check_plan",
                        args,
                    )

                    assert result.isError

    asyncio.run(run())
