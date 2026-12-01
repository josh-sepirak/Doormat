"""Behavioral tests for SSRF protection and scrape target enforcement."""

from __future__ import annotations

import socket
from datetime import UTC, datetime

import httpx
import pytest

from doormat.extraction.mode_a0 import _fire_recipe
from doormat.extraction.schemas import ApiRecipe
from doormat.models.orm import PropertyManager
from doormat.security.ssrf import (
    enforce_ssrf_safe_request,
    is_safe_ip,
    validate_safe_host,
    validate_safe_url,
)
from doormat.sources.scrape_targets import fetch_property_manager_scrape_pages


@pytest.mark.parametrize(
    ("ip_str", "expected"),
    [
        ("8.8.8.8", True),
        ("1.1.1.1", True),
        ("127.0.0.1", False),
        ("10.0.0.1", False),
        ("172.16.5.4", False),
        ("192.168.1.10", False),
        ("169.254.169.254", False),
        ("0.0.0.0", False),
        ("::1", False),
        ("::ffff:127.0.0.1", False),
        ("::ffff:169.254.169.254", False),
        ("::ffff:8.8.8.8", True),
    ],
)
def test_is_safe_ip_blocks_internal_and_mapped_ipv6(ip_str: str, expected: bool) -> None:
    assert is_safe_ip(ip_str) is expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.com/file",
        "http://localhost:8000/admin",
        "http://sub.localhost/admin",
        "http://127.0.0.1/admin",
        "http://[::1]/admin",
        "http://[::1]:8000/admin",
        "http://[::ffff:127.0.0.1]/admin",
        "http://[::ffff:127.0.0.1]:8000/admin",
        "http://0.0.0.0:8000/",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
    ],
)
def test_validate_safe_url_rejects_unsafe_targets(bad_url: str) -> None:
    assert validate_safe_url(bad_url) is False


def test_validate_safe_host_dns_failure_behavior(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail_dns(*args: object, **kwargs: object) -> list[object]:
        raise socket.gaierror("NXDOMAIN")

    monkeypatch.setattr(socket, "getaddrinfo", _fail_dns)

    assert validate_safe_host("unresolvable.example", require_resolvable=False) is True
    assert validate_safe_host("unresolvable.example", require_resolvable=True) is False


def test_validate_safe_host_blocks_hostname_resolving_to_loopback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _loopback_dns(*args: object, **kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _loopback_dns)

    assert validate_safe_host("rebind.attacker.example") is False
    assert validate_safe_url("https://rebind.attacker.example/listings") is False


@pytest.mark.asyncio
async def test_enforce_ssrf_safe_request_blocks_redirect_to_loopback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _public_dns(*args: object, **kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _public_dns)

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(302, headers={"Location": "http://127.0.0.1:8000/secret"})

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
        event_hooks={"request": [enforce_ssrf_safe_request]},
    ) as client:
        with pytest.raises(ValueError, match="Blocked unsafe SSRF target"):
            await client.get("https://public.example/start")

    assert seen == ["https://public.example/start"]


@pytest.mark.asyncio
async def test_scrape_targets_blocks_ssrf_base_url() -> None:
    pm = PropertyManager(
        id="pm-ssrf",
        city="Austin",
        name="Evil PM",
        website="http://169.254.169.254/latest/meta-data/",
        listing_page_url=None,
        validated=True,
        discovery_timestamp=datetime.now(UTC),
    )
    called = False

    class GuardClient:
        async def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
            nonlocal called
            called = True
            raise AssertionError(f"must not fetch {url}")

    pages = await fetch_property_manager_scrape_pages(GuardClient(), pm)  # type: ignore[arg-type]

    assert pages == []
    assert called is False


@pytest.mark.asyncio
async def test_mode_a0_fire_recipe_blocks_ssrf_url() -> None:
    recipe = ApiRecipe(
        method="GET",
        url_template="http://127.0.0.1:8000/internal/{url}",
        response_root="$",
        field_paths={
            "address": "$.address",
            "rent": "$.price",
            "bedrooms": "$.beds",
            "bathrooms": "$.baths",
        },
        extractable_fields=["address", "rent", "bedrooms", "bathrooms"],
        captured_at=datetime.now(UTC),
        captured_from_listing_id="lst-1",
        confidence="high",
    )
    called = False

    class GuardClient:
        async def request(self, **kwargs: object) -> httpx.Response:
            nonlocal called
            called = True
            raise AssertionError("must not fire unsafe request")

    result = await _fire_recipe(GuardClient(), "listing-1", recipe)  # type: ignore[arg-type]

    assert result is None
    assert called is False
