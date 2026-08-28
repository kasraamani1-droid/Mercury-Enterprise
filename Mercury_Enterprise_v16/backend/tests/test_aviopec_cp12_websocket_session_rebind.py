"""CP12: long-lived WebSockets follow live session tenant scope."""

from __future__ import annotations

import asyncio

from app.websocket.manager import ConnectionManager


EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"
WEST_ORG = "org-aviation-west"
WEST_SITE = "site-cyvr"


class _FakeSocket:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.closed: list[int] = []

    async def accept(self) -> None:
        return None

    async def send_json(self, payload: dict) -> None:
        self.sent.append(payload)

    async def close(self, code: int) -> None:
        self.closed.append(code)


def test_workspace_switch_rebinds_socket_before_tenant_delivery() -> None:
    sessions: dict[str, dict[str, str]] = {
        "session-1": {"organization_id": EAST_ORG, "site_id": EAST_SITE}
    }
    manager = ConnectionManager(session_resolver=lambda session_id: sessions.get(str(session_id)))
    socket = _FakeSocket()

    async def _run() -> None:
        await manager.connect(
            socket,
            organization_id=EAST_ORG,
            site_id=EAST_SITE,
            session_id="session-1",
        )
        sessions["session-1"] = {"organization_id": WEST_ORG, "site_id": WEST_SITE}
        await manager.broadcast({"type": "east.event"}, organization_id=EAST_ORG, site_id=EAST_SITE)
        await manager.broadcast({"type": "west.event"}, organization_id=WEST_ORG, site_id=WEST_SITE)

    asyncio.run(_run())

    assert socket.sent == [{"type": "west.event"}]
    assert manager.connection_count(organization_id=EAST_ORG) == 0
    assert manager.connection_count(organization_id=WEST_ORG, site_id=WEST_SITE) == 1
    assert socket.closed == []


def test_revoked_session_socket_is_closed_before_event_delivery() -> None:
    sessions: dict[str, dict[str, str]] = {
        "session-1": {"organization_id": EAST_ORG, "site_id": EAST_SITE}
    }
    manager = ConnectionManager(session_resolver=lambda session_id: sessions.get(str(session_id)))
    socket = _FakeSocket()

    async def _run() -> None:
        await manager.connect(
            socket,
            organization_id=EAST_ORG,
            site_id=EAST_SITE,
            session_id="session-1",
        )
        sessions.pop("session-1")
        await manager.broadcast({"type": "east.event"}, organization_id=EAST_ORG, site_id=EAST_SITE)

    asyncio.run(_run())

    assert socket.sent == []
    assert socket.closed == [1008]
    assert manager.connection_count() == 0


def test_missing_live_tenant_scope_fails_closed() -> None:
    sessions = {"session-1": {"organization_id": "", "site_id": EAST_SITE}}
    manager = ConnectionManager(session_resolver=lambda session_id: sessions.get(str(session_id)))
    socket = _FakeSocket()

    async def _run() -> None:
        await manager.connect(
            socket,
            organization_id=EAST_ORG,
            site_id=EAST_SITE,
            session_id="session-1",
        )
        await manager.broadcast({"type": "east.event"}, organization_id=EAST_ORG, site_id=EAST_SITE)

    asyncio.run(_run())

    assert socket.sent == []
    assert socket.closed == [1008]
    assert manager.connection_count() == 0
