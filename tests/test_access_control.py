"""Verify landlord-account isolation and fail-closed authorization."""
from dataclasses import replace

import pytest

from app.access_control import can_access_screening_report


@pytest.mark.parametrize(
    "manager_id,report_id,expected",
    [
        ("pm-001", "rep-001", True),
        ("pm-001", "rep-002", False),
        ("pm-001", "rep-003", True),
        ("pm-002", "rep-001", False),
        ("pm-002", "rep-002", True),
        ("pm-002", "rep-003", False),
    ],
)
def test_account_boundary(
    property_managers,
    screening_reports,
    properties,
    tenants,
    manager_id,
    report_id,
    expected,
):
    actor = next(
        pm for pm in property_managers
        if pm.id == manager_id
    )

    report = next(
        rep for rep in screening_reports
        if rep.id == report_id
    )

    assert can_access_screening_report(
        actor,
        report,
        properties=properties,
        tenants=tenants,
    ) is expected


@pytest.mark.parametrize(
    "defect",
    [
        "missing_tenant",
        "missing_property",
        "duplicate_tenant",
        "duplicate_property",
        "conflicting_tenant",
        "conflicting_property",
        "blank_account",
    ],
)
def test_invalid_relationships_fail_closed(
    property_managers,
    screening_reports,
    properties,
    tenants,
    defect,
):
    actor = next(
        pm for pm in property_managers
        if pm.id == "pm-001"
    )

    report = next(
        rep for rep in screening_reports
        if rep.id == "rep-001"
    )

    tenant = next(
        t for t in tenants
        if t.id == report.tenant_id
    )

    prop = next(
        p for p in properties
        if p.id == tenant.property_id
    )

    other = next(
        p for p in properties
        if p.landlord_account_id != actor.landlord_account_id
    )

    # Copy fixture lists to avoid modifying the original seed data.
    tenants = list(tenants)
    properties = list(properties)

    if defect == "missing_tenant":
        tenants.remove(tenant)

    elif defect == "missing_property":
        properties.remove(prop)

    elif defect == "duplicate_tenant":
        tenants.append(tenant)

    elif defect == "duplicate_property":
        properties.append(prop)

    elif defect == "conflicting_tenant":
        tenants.append(
            replace(tenant, property_id=other.id)
        )

    elif defect == "conflicting_property":
        properties.append(
            replace(
                prop,
                landlord_account_id=other.landlord_account_id,
            )
        )

    elif defect == "blank_account":
        properties = [
            replace(p, landlord_account_id=" ")
            if p == prop else p
            for p in properties
        ]

        actor = replace(actor, landlord_account_id=" ")

    assert can_access_screening_report(
        actor,
        report,
        properties=properties,
        tenants=tenants,
    ) is False
