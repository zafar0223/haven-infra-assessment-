"""Authorize screening report access at the landlord-account boundary."""
from app.models import PropertyManager, ScreeningReport, Property, Tenant


def can_access_screening_report(
    actor: PropertyManager,
    report: ScreeningReport,
    *,
    properties: list[Property],
    tenants: list[Tenant],
) -> bool:
    """Return whether the actor owns the report's account; fail closed."""
    matching_tenants = [
        tenant for tenant in tenants
        if tenant.id == report.tenant_id
    ]

    if len(matching_tenants) != 1:
        return False

    matching_properties = [
        prop for prop in properties
        if prop.id == matching_tenants[0].property_id
    ]

    if len(matching_properties) != 1:
        return False

    account_id = matching_properties[0].landlord_account_id

    return (
        bool(account_id.strip())
        and actor.landlord_account_id == account_id
    )
