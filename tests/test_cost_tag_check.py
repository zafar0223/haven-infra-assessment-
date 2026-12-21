"""
Write tests here proving:
  1. Happy path: running the check against fixtures/plan.json flags the resources that are
     missing `landlord_account_id` and passes the rest. Work out the right result for every
     entry in the fixture from the rules in scripts/cost_tag_check.py.
  2. Idempotency: running the check twice against the same plan file produces the same
     result both times, with no duplicated output.

Use a test double / your own in-memory plan dict where you don't need a real file on disk —
you don't need to shell out to the real script for every case.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.cost_tag_check import check_plan, find_missing_tags


ROOT = Path(__file__).resolve().parents[1]

FIXTURE = ROOT / "fixtures/plan.json"

SCRIPT = ROOT / "scripts/cost_tag_check.py"

EXPECTED = [
    "aws_lambda_function.mls_feed_sync",
    "aws_s3_bucket.listing_media",
    "aws_s3_bucket.scratch",
]


def test_original_fixture_and_idempotency(capsys):
    """Verify exact fixture findings and repeated execution."""

    original = FIXTURE.read_bytes()

    assert find_missing_tags(json.loads(original)) == EXPECTED

    for _ in range(2):

        assert check_plan(str(FIXTURE)) == 1

        assert capsys.readouterr().out.splitlines() == [
            f"{address}: missing or blank landlord_account_id"
            for address in EXPECTED
        ]

    assert FIXTURE.read_bytes() == original


@pytest.mark.parametrize(
    "plan",
    [
        {},
        [],
        None,
        {
            "resource_changes": [],
            "unrelated": True,
        },
        {
            "resource_changes": [],
            "kind": "inventory",
        },
        {
            "format_version": "2.0",
            "resource_changes": [],
        },
        {
            "format_version": "garbage",
            "resource_changes": [],
        },
        {
            "format_version": None,
            "resource_changes": [],
        },
        {
            "format_version": 1.2,
            "resource_changes": [],
        },
        {
            "format_version": "1.2",
        },
        {
            "resource_changes": None,
        },
        {
            "format_version": "1.2",
            "resource_changes": [
                {
                    "address": "x",
                    "change": {
                        "actions": ["no-op"],
                    },
                }
            ],
        },
    ],
)
def test_unrelated_or_invalid_document(
    plan,
    tmp_path,
    capsys,
):
    """Reject unrelated JSON through the parser and CLI."""

    with pytest.raises(ValueError):
        find_missing_tags(plan)

    path = tmp_path / "invalid.json"

    path.write_text(
        json.dumps(plan),
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        check_plan(str(path))

    assert capsys.readouterr().out == ""

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(path),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2

    assert result.stdout == ""

    assert "Cannot check plan:" in result.stderr


@pytest.mark.parametrize(
    "plan",
    [
        {
            "resource_changes": [],
        },
        {
            "format_version": "1.2",
            "resource_changes": [],
        },
        {
            "format_version": "1.9",
            "terraform_version": "1.9.0",
            "resource_changes": [],
            "future_metadata": {},
        },
    ],
)
def test_valid_empty_plan(
    plan,
    tmp_path,
    capsys,
):
    """Preserve successful handling of valid empty plans."""

    assert find_missing_tags(plan) == []

    path = tmp_path / "empty.json"

    path.write_text(
        json.dumps(plan),
        encoding="utf-8",
    )

    assert check_plan(str(path)) == 0

    assert capsys.readouterr().out == ""

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(path),
        ],
        capture_output=True,
        text=True,
    )

    assert (
        result.returncode,
        result.stdout,
        result.stderr,
    ) == (0, "", "")


@pytest.mark.parametrize(
    "actions",
    [
        ["nonsense"],
        ["create", "nonsense"],
        [],
        ["no-op", "update"],
        ["create", "create"],
        [None],
        "create",
    ],
)
def test_invalid_actions(actions):
    """Reject unsupported or malformed Terraform actions."""

    plan = {
        "resource_changes": [
            {
                "address": "custom.item",
                "type": "custom",
                "change": {
                    "actions": actions,
                    "after": {
                        "tags": {},
                    },
                },
            }
        ],
    }

    with pytest.raises(
        ValueError,
        match="actions",
    ):
        find_missing_tags(plan)


@pytest.mark.parametrize(
    "actions,expected",
    [
        (
            ["forget"],
            [],
        ),
        (
            ["create", "forget"],
            ["custom.item"],
        ),
        (
            ["delete", "create"],
            ["custom.item"],
        ),
    ],
)
def test_supported_actions(actions, expected):
    """Preserve valid removal and replacement action handling."""

    plan = {
        "resource_changes": [
            {
                "address": "custom.item",
                "type": "custom",
                "change": {
                    "actions": actions,
                    "after": {
                        "tags": {},
                    },
                },
            }
        ],
    }

    assert find_missing_tags(plan) == expected
