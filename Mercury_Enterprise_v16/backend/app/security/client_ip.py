"""Trusted-proxy client IP resolution for rate limiting.

Forwarded headers (X-Forwarded-For, Forwarded, X-Real-IP) are ignored unless
the immediate TCP peer is an explicitly configured trusted proxy.

Chain rule (right-to-left):
  When the peer is trusted, parse the chosen forwarded list and walk from the
  right (closest hop). Skip trusted-proxy addresses and unparseable tokens.
  The first remaining valid address that is not a trusted proxy is the client.
  If none remains, use the immediate peer.

Default: MERCURY_TRUSTED_PROXIES is empty — always use the direct peer.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Mapping
from typing import Any

from ..core.config import settings

_DISABLE_WORDS = frozenset({"unknown", "null", "none", "-"})


def parse_ip_literal(raw: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Parse a single hop token. Malformed values return None (ignored)."""
    text = (raw or "").strip().strip('"').strip("'")
    if not text:
        return None
    lowered = text.lower()
    if lowered.startswith("for="):
        text = text[4:].strip().strip('"').strip("'")
        lowered = text.lower()
    if lowered in _DISABLE_WORDS or text.startswith("_"):
        return None
    if text.startswith("["):
        end = text.find("]")
        if end == -1:
            return None
        inner = text[1:end]
        try:
            addr = ipaddress.ip_address(inner)
        except ValueError:
            return None
        return _canonical_ip(addr)
    # IPv4 with optional :port (exactly one colon, and a dotted quad).
    if text.count(":") == 1 and "." in text:
        host, _port = text.rsplit(":", 1)
        text = host
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return None
    return _canonical_ip(addr)


def _canonical_ip(addr: ipaddress.IPv4Address | ipaddress.IPv6Address):
    mapped = getattr(addr, "ipv4_mapped", None)
    if mapped is not None:
        return mapped
    return addr


def parse_proxy_networks(
    entries: Iterable[str] | None,
    *,
    fail_closed: bool = False,
) -> tuple[ipaddress._BaseNetwork, ...]:
    """Parse configured trusted-proxy IPs and CIDRs. Invalid entries are skipped unless fail_closed."""
    networks: list[ipaddress._BaseNetwork] = []
    for item in entries or ():
        raw = str(item or "").strip()
        if not raw:
            continue
        try:
            if "/" in raw:
                networks.append(ipaddress.ip_network(raw, strict=False))
            else:
                addr = ipaddress.ip_address(raw)
                networks.append(ipaddress.ip_network(f"{addr}/{addr.max_prefixlen}"))
        except ValueError as exc:
            if fail_closed:
                raise RuntimeError(f"Invalid MERCURY_TRUSTED_PROXIES entry: {raw}") from exc
    return tuple(networks)


def ip_in_networks(addr, networks: Iterable[ipaddress._BaseNetwork]) -> bool:
    candidate = _canonical_ip(addr)
    for network in networks:
        try:
            if candidate in network:
                return True
        except TypeError:
            continue
    return False


def peer_is_trusted(peer: str | None, networks: Iterable[ipaddress._BaseNetwork]) -> bool:
    addr = parse_ip_literal(peer)
    if addr is None:
        return False
    return ip_in_networks(addr, networks)


def _split_forwarded_for(header: str) -> list[str]:
    return [part.strip() for part in header.split(",") if part.strip()]


def _split_forwarded_rfc7239(header: str) -> list[str]:
    """Extract for= tokens from RFC 7239 Forwarded, left-to-right."""
    tokens: list[str] = []
    for element in header.split(","):
        for param in element.split(";"):
            piece = param.strip()
            if piece.lower().startswith("for="):
                tokens.append(piece[4:].strip())
    return tokens


def select_client_from_chain(
    hops: list[str],
    *,
    networks: Iterable[ipaddress._BaseNetwork],
) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Right-to-left: skip trusted proxies and junk; first untrusted IP is the client."""
    for token in reversed(hops):
        addr = parse_ip_literal(token)
        if addr is None:
            continue
        if ip_in_networks(addr, networks):
            continue
        return addr
    return None


def resolve_client_ip(
    peer: str | None,
    *,
    x_forwarded_for: str | None = None,
    forwarded: str | None = None,
    x_real_ip: str | None = None,
    trusted_proxies: Iterable[str] | None = None,
) -> str:
    """Return the rate-limit identity. Never trusts forwarded headers from an untrusted peer."""
    networks = parse_proxy_networks(trusted_proxies if trusted_proxies is not None else getattr(settings, "trusted_proxies", []) or [])
    peer_text = (peer or "").strip() or "unknown"
    if not networks or not peer_is_trusted(peer_text, networks):
        addr = parse_ip_literal(peer_text)
        return str(addr) if addr is not None else peer_text

    hops: list[str] = []
    xff = (x_forwarded_for or "").strip()
    fwd = (forwarded or "").strip()
    real_ip = (x_real_ip or "").strip()
    if xff:
        hops = _split_forwarded_for(xff)
    elif fwd:
        hops = _split_forwarded_rfc7239(fwd)
    elif real_ip:
        hops = [real_ip]

    chosen = select_client_from_chain(hops, networks=networks)
    if chosen is not None:
        return str(chosen)
    addr = parse_ip_literal(peer_text)
    return str(addr) if addr is not None else peer_text


def resolve_client_ip_from_request(request: Any) -> str:
    headers: Mapping[str, str] = getattr(request, "headers", {}) or {}
    client = getattr(request, "client", None)
    peer = getattr(client, "host", None) if client is not None else None
    return resolve_client_ip(
        peer,
        x_forwarded_for=headers.get("x-forwarded-for") if hasattr(headers, "get") else None,
        forwarded=headers.get("forwarded") if hasattr(headers, "get") else None,
        x_real_ip=headers.get("x-real-ip") if hasattr(headers, "get") else None,
        trusted_proxies=getattr(settings, "trusted_proxies", []) or [],
    )
