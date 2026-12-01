"""SSRF protection utilities for validating user-supplied targets."""

import ipaddress
import socket
from urllib.parse import urlparse

import httpx


def is_safe_ip(ip_str: str) -> bool:
    """Return True if the IP is public and safe (not private, loopback, link-local, or metadata)."""
    try:
        ip = ipaddress.ip_address(ip_str)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        return not (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        )
    except ValueError:
        return False


def _normalize_host(host: str) -> str:
    cleaned = host.strip().lower().rstrip(".")
    if not cleaned:
        return ""
    if cleaned.startswith("[") and "]" in cleaned:
        return cleaned[1 : cleaned.index("]")].rstrip(".")
    if cleaned.count(":") == 1:
        return cleaned.split(":", 1)[0].rstrip(".")
    return cleaned


def validate_safe_host(host: str, *, require_resolvable: bool = False) -> bool:
    """Validate that host does not resolve to private, loopback, or metadata addresses."""
    cleaned = _normalize_host(host)
    if not cleaned:
        return False

    if cleaned in (
        "localhost",
        "127.0.0.1",
        "::1",
        "0.0.0.0",
        "metadata.google.internal",
    ) or cleaned.endswith(".localhost"):
        return False

    try:
        ip = ipaddress.ip_address(cleaned)
        return is_safe_ip(str(ip))
    except ValueError:
        pass

    try:
        addrs = socket.getaddrinfo(cleaned, None)
        if not addrs and require_resolvable:
            return False
        return all(is_safe_ip(str(sockaddr[0])) for _, _, _, _, sockaddr in addrs)
    except (socket.gaierror, socket.herror, OSError):
        return not require_resolvable


def validate_safe_url(url: str, *, require_resolvable: bool = False) -> bool:
    """Validate that a URL uses http(s) and does not point to internal/SSRF targets."""
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https"):
            return False
        host = p.hostname or ""
        return validate_safe_host(host, require_resolvable=require_resolvable)
    except Exception:
        return False


async def enforce_ssrf_safe_request(request: httpx.Request) -> None:
    """httpx request hook blocking initial and redirected requests to unsafe SSRF targets."""
    url = str(request.url)
    if not validate_safe_url(url, require_resolvable=True):
        raise ValueError(f"Blocked unsafe SSRF target: {request.url.host}")
