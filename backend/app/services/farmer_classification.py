"""Farmer categories based on the approved hectare boundaries.

The existing Farmer workflow has an explicit total cultivated area field in
acres. Until the business confirms whether policy intends owned, leased, or
combined landholding, that field is the selected input basis and is converted
to hectares. The reusable classification function accepts hectares directly.
"""
from decimal import Decimal, InvalidOperation

ACRES_TO_HECTARES = Decimal("0.40468564224")


def classify_landholding_hectares(hectares):
    """Return the approved category for a finite, non-negative hectare value."""
    if hectares is None:
        return None
    try:
        value = Decimal(str(hectares))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Landholding hectares must be a finite non-negative number") from exc
    if not value.is_finite() or value < 0:
        raise ValueError("Landholding hectares must be a finite non-negative number")
    if value < Decimal("1.00"):
        return "Marginal"
    if value < Decimal("2.00"):
        return "Small"
    if value < Decimal("4.00"):
        return "Semi-Medium"
    if value < Decimal("10.00"):
        return "Medium"
    return "Large"


def classify_area_acres(acres):
    """Classify stored acres through the same hectare-based business rule."""
    if acres is None:
        return None
    try:
        value = Decimal(str(acres))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Landholding acres must be a finite non-negative number") from exc
    if not value.is_finite() or value < 0:
        raise ValueError("Landholding acres must be a finite non-negative number")
    return classify_landholding_hectares(value * ACRES_TO_HECTARES)


def hectares_to_acres(hectares):
    return Decimal(str(hectares)) / ACRES_TO_HECTARES
