"""Expose the Haven cost checker over MCP stdio."""
import json
import os
import re
import stat
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from scripts.cost_tag_check import find_missing_tags


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MAX_BYTES = 5 * 1024 * 1024

mcp = FastMCP("haven-cost-checker")


def load_plan(plan_path: str) -> dict:
    """Safely load and validate a permitted Terraform JSON plan."""

    if not isinstance(plan_path, str) or not re.fullmatch(
        r"(?:fixtures/)?[A-Za-z0-9_-][A-Za-z0-9_.-]*\.json",
        plan_path,
    ):
        raise ValueError("Use a JSON filename inside fixtures/")

    name = plan_path.rsplit("/", 1)[-1]

    try:
        root = os.open(
            FIXTURES,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
        )

        try:
            fd = os.open(
                name,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=root,
            )

            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(
                    os.fstat(stream.fileno()).st_mode
                ):
                    raise ValueError("Plan must be a regular file")

                data = stream.read(MAX_BYTES + 1)

        finally:
            os.close(root)

    except OSError:
        raise ValueError(
            "Cannot open permitted plan file"
        ) from None

    if len(data) > MAX_BYTES:
        raise ValueError("Plan exceeds size limit")

    try:
        plan = json.loads(data)

    except (ValueError, RecursionError):
        raise ValueError("Invalid JSON plan") from None

    if (
        not isinstance(plan, dict)
        or not isinstance(plan.get("resource_changes"), list)
    ):
        raise ValueError("Expected resource_changes list")

    for resource in plan["resource_changes"]:
        if (
            not isinstance(resource, dict)
            or not isinstance(resource.get("address"), str)
            or not resource["address"].strip()
        ):
            raise ValueError("Invalid resource address")

        change = resource.get("change")

        if (
            not isinstance(change, dict)
            or not isinstance(change.get("actions"), list)
            or not change["actions"]
            or not all(
                isinstance(action, str)
                for action in change["actions"]
            )
        ):
            raise ValueError("Invalid resource actions")

        if (
            {"create", "update"}.intersection(change["actions"])
            and not isinstance(change.get("after"), dict)
        ):
            raise ValueError("Invalid resource after state")

    return plan


@mcp.tool()
def check_plan(plan_path: str) -> dict:
    """Check a JSON plan in fixtures/ for missing landlord_account_id tags."""

    plan = load_plan(plan_path)
    addresses = find_missing_tags(plan)

    return {
        "missing_addresses": addresses,
        "count": len(addresses),
        "passed": not addresses,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
