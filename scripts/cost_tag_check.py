"""
B2, part 2 — implement the cost-tagging check.

Read fixtures/plan.json for the shape of a `terraform show -json` plan: a `resource_changes`
list, where each entry has a `type`, an `address`, and `change.after`.

Implement check_plan() so it:
  - Looks at every resource whose `change.actions` includes "create" or "update". A replace
    shows up as ["delete", "create"], so it counts. Skip everything else: "no-op", "read" and
    a pure "delete".
  - Only checks resources that can carry tags. An entry is taggable when `change.after` has a
    `tags` key (its value may be null or {}). An entry with no `tags` key, such as a lifecycle
    configuration, is not taggable and must not be flagged.
  - Reads a resource's effective tags from `tags_all` when that key is present, and from `tags`
    otherwise (provider default_tags only show up in `tags_all`).
  - Fails (returns a non-zero exit code) if the effective tags are missing `landlord_account_id`
    or it is blank. That tag identifies the real billing unit, per README.md's domain model —
    not whatever tag the resource happens to already carry.
  - Is idempotent: running this twice against the same plan file produces the same result,
    with no duplicate output and no flipped pass/fail.
  - Prints which specific resource address(es) are missing the tag.

Run manually: python scripts/cost_tag_check.py fixtures/plan.json
"""
import json
import re
import sys


def check_plan(plan_path: str) -> int:
    """
    Returns an exit code: 0 if every taggable resource being created/changed has a non-blank
    `landlord_account_id`, non-zero otherwise.
    """
    with open(plan_path, encoding="utf-8") as stream:
        plan = json.load(stream)

    findings = find_missing_tags(plan)

    for address in sorted(findings):
        print(f"{address}: missing or blank landlord_account_id")

    return 1 if findings else 0


def validate_plan(plan: dict) -> None:
    """Validate the supported Terraform plan envelope and change records."""

    if (
        not isinstance(plan, dict)
        or not isinstance(plan.get("resource_changes"), list)
    ):
        raise ValueError("Expected resource_changes list")

    if "format_version" in plan:
        version = plan["format_version"]

        if (
            not isinstance(version, str)
            or not re.fullmatch(r"1\.[0-9]+", version)
        ):
            raise ValueError(
                "Unsupported Terraform plan format_version"
            )

    elif set(plan) != {"resource_changes"}:
        raise ValueError(
            "Unversioned plan must contain only resource_changes"
        )

    allowed_actions = {
        ("create",),
        ("update",),
        ("delete",),
        ("no-op",),
        ("read",),
        ("delete", "create"),
        ("create", "delete"),
        ("forget",),
        ("create", "forget"),
    }

    for resource in plan["resource_changes"]:

        if (
            not isinstance(resource, dict)
            or not isinstance(resource.get("address"), str)
            or not resource["address"].strip()
        ):
            raise ValueError("Invalid resource address")

        if "type" in resource or "format_version" in plan:

            if (
                not isinstance(resource.get("type"), str)
                or not resource["type"].strip()
            ):
                raise ValueError("Invalid resource type")

        change = resource.get("change")

        if not isinstance(change, dict):
            raise ValueError("Invalid resource change")

        actions = change.get("actions")

        if (
            not isinstance(actions, list)
            or not all(
                isinstance(action, str)
                for action in actions
            )
            or tuple(actions) not in allowed_actions
        ):
            raise ValueError("Invalid resource actions")

        if (
            {"create", "update"}.intersection(actions)
            and not isinstance(change.get("after"), dict)
        ):
            raise ValueError("Invalid resource after state")


def find_missing_tags(plan: dict) -> list[str]:
    """Return sorted unique resource addresses missing billing tags."""

    validate_plan(plan)

    findings = set()

    for resource in plan["resource_changes"]:

        change = resource["change"]

        if not {"create", "update"}.intersection(
            change["actions"]
        ):
            continue

        after = change.get("after")

        if not isinstance(after, dict) or "tags" not in after:
            continue

        tags = after.get("tags_all", after["tags"])

        account = (
            tags.get("landlord_account_id")
            if isinstance(tags, dict)
            else None
        )

        if not isinstance(account, str) or not account.strip():
            findings.add(resource["address"])

    return sorted(findings)


if __name__ == "__main__":

    if len(sys.argv) != 2:
        print(
            "Usage: python scripts/cost_tag_check.py PLAN.json",
            file=sys.stderr,
        )
        sys.exit(2)

    try:
        sys.exit(check_plan(sys.argv[1]))

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
    ) as exc:
        print(
            f"Cannot check plan: {exc}",
            file=sys.stderr,
        )
        sys.exit(2)
