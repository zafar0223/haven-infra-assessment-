"""Test generic cost-tag validation and deterministic CLI behaviour."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.cost_tag_check import check_plan


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures/plan.json"
SCRIPT = ROOT / "scripts/cost_tag_check.py"


def test_fixture_and_idempotency(capsys):
    original = FIXTURE.read_bytes()

    assert check_plan(str(FIXTURE)) == 1
    first = capsys.readouterr().out

    assert first.splitlines() == [
        f"{address}: missing or blank landlord_account_id"
        for address in sorted([
            "aws_s3_bucket.listing_media",
            "aws_lambda_function.mls_feed_sync",
            "aws_s3_bucket.scratch",
        ])
    ]

    assert check_plan(str(FIXTURE)) == 1
    assert capsys.readouterr().out == first

    assert FIXTURE.read_bytes() == original


@pytest.mark.parametrize(
    "actions,after,expected",
    [
        (["create"], {"tags": {}}, 1),
        (["update"], {"tags": None}, 1),
        (["delete", "create"], {"tags": {}}, 1),
        (["create", "delete"], {"tags": {}}, 1),
        (["delete"], None, 0),
        (["no-op"], {"tags": {}}, 0),
        (["read"], {"tags": {}}, 0),
        (["create"], {"name": "untaggable"}, 0),
        (["create"], {"tags_all": {}}, 0),
        (["create"], {"tags": {"tenant_id": "t1"}}, 1),
        (
            ["create"],
            {"tags": {"landlord_account_id": "la-001"}},
            0,
        ),
        (
            ["create"],
            {
                "tags": {},
                "tags_all": {"landlord_account_id": "la-001"},
            },
            0,
        ),
        (
            ["create"],
            {
                "tags": {"landlord_account_id": "la-001"},
                "tags_all": {},
            },
            1,
        ),
        (
            ["create"],
            {
                "tags": {"landlord_account_id": "la-001"},
                "tags_all": None,
            },
            1,
        ),
        (
            ["create"],
            {"tags": {"landlord_account_id": " \t"}},
            1,
        ),
        (
            ["create"],
            {"tags": {"landlord_account_id": ""}},
            1,
        ),
        (
            ["create"],
            {"tags": {"landlord_account_id": None}},
            1,
        ),
        (
            ["create"],
            {"tags": {"landlord_account_id": 123}},
            1,
        ),
    ],
)
def test_generic_resource(
    tmp_path, capsys, actions, after, expected
):
    address = "module.example.custom_resource.item[0]"

    plan = {
        "resource_changes": [
            {
                "address": address,
                "type": "custom_resource",
                "change": {
                    "actions": actions,
                    "after": after,
                },
            }
        ]
    }

    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")

    assert check_plan(str(path)) == expected

    assert capsys.readouterr().out == (
        f"{address}: missing or blank landlord_account_id\n"
        if expected
        else ""
    )


def test_cli_fixture_copies(tmp_path):
    original = FIXTURE.read_bytes()
    plan = json.loads(original)

    for resource in plan["resource_changes"]:
        after = resource["change"]["after"]

        if isinstance(after, dict) and "tags" in after:
            after["tags"] = {
                "landlord_account_id": "la-001"
            }

            if "tags_all" in after:
                after["tags_all"] = {
                    "landlord_account_id": "la-001"
                }

    path = tmp_path / "fixed.json"
    path.write_text(json.dumps(plan), encoding="utf-8")

    def run(file):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(file)],
            capture_output=True,
            text=True,
        )

    for _ in range(2):
        result = run(path)

        assert (result.returncode, result.stdout) == (0, "")

    plan["resource_changes"][0]["change"]["after"]["tags_all"] = {}

    path.write_text(json.dumps(plan), encoding="utf-8")

    first, second = run(path), run(path)

    assert first.returncode == second.returncode == 1

    assert first.stdout == second.stdout == (
        "aws_s3_bucket.landlord_media[0]: "
        "missing or blank landlord_account_id\n"
    )

    assert FIXTURE.read_bytes() == original


def test_cli_errors(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")

    for args in (
        [],
        [str(bad)],
        [str(tmp_path / "missing.json")],
    ):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 2
        assert result.stderr
