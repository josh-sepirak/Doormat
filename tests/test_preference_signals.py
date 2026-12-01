"""Behavioral tests for preference signal extraction."""

from doormat.preference_signals import (
    derive_run_filter_overrides,
    extract_max_price,
    extract_min_bathrooms,
    extract_min_bedrooms,
    extract_pets_required,
)


def test_extract_pets_required_matches_wizard_phrases() -> None:
    assert extract_pets_required("2-bedroom rental. Pet policy: dog-friendly.") is True
    assert extract_pets_required("Studio rental. Pet policy: cat-friendly.") is True
    assert extract_pets_required("Pet friendly backyard home") is True
    assert extract_pets_required("2BR near transit, no pets") is None


def test_extract_min_bedrooms_and_bathrooms_handle_plus_suffixes() -> None:
    assert extract_min_bedrooms("3+ br home in Austin") == 3
    assert extract_min_bedrooms("2+-bedroom apartment") == 2
    assert extract_min_bathrooms("2+-bathroom rental") == 2.0
    assert extract_min_bathrooms("2+ bathrooms required") == 2.0
    assert extract_min_bathrooms("1.5-bathroom apartment") == 1.5


def test_derive_run_filter_overrides_handles_onboarding_wizard_synthesis() -> None:
    description = (
        "2-bedroom, 2+-bathroom rental in Austin, TX under $2,800/mo. "
        "Pet policy: dogs allowed (dog-friendly). Room for 12ft trampoline"
    )
    overrides = derive_run_filter_overrides(description, '["craigslist", "zillow", "facebook"]')

    assert overrides["max_price"] == 2800.0
    assert overrides["min_bedrooms"] == 2
    assert overrides["min_bathrooms"] == 2.0
    assert overrides["pets_required"] is True
    assert overrides["sources_enabled"] == ["craigslist", "zillow", "facebook"]
    assert extract_max_price(description) == 2800.0
