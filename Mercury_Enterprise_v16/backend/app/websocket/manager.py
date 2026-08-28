from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from fastapi import WebSocket

from ..security.sessions import session_store


class ConnectionManager:
    """WebSocket fan-out scoped by organization and site.

    Heartbeats may omit tenant filters (broadcast to all authenticated sockets).
    Incident and timeline events must pass organization_id and site_id so
    cross-tenant subscribers never receive another tenant's payloads.
    """

    def __init__(
        self,
        session_resolver: Callable[[str | None], dict[str, Any] | None] | None = None,
    ) -> None:
        self._connections: dict[WebSocket, dict[str, str]] = {}
        self._lock = asyncio.Lock()
        self._session_resolver = session_resolver or session_store.get

    async def connect(
        self,
        websocket: WebSocket,
        *,
        organization_id: str,
        site_id: str,
        session_id: str | None = None,
    ) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[websocket] = {
                "organization_id": str(organization_id),
                "site_id": str(site_id),
                "session_id": str(session_id or ""),
            }

    async def refresh(self, websocket: WebSocket) -> dict[str, Any] | None:
        """Rebind a socket to its live session scope, failing closed if revoked."""
        async with self._lock:
            scope = self._connections.get(websocket)
        if scope is None:
            return None
        session_id = scope.get("session_id", "")
        if not session_id:
            return dict(scope)
        live = self._session_resolver(session_id)
        if live is None:
            await self._close_and_disconnect(websocket)
            return None
        organization_id = str(live.get("organization_id") or "")
        site_id = str(live.get("site_id") or "")
        if not organization_id or not site_id:
            await self._close_and_disconnect(websocket)
            return None
        async with self._lock:
            current = self._connections.get(websocket)
            if current is not None:
                current["organization_id"] = organization_id
                current["site_id"] = site_id
        return live

    async def _close_and_disconnect(self, websocket: WebSocket) -> None:
        try:
            await websocket.close(code=1008)
        except Exception:
            pass
        await self.disconnect(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(websocket, None)

    async def broadcast(
        self,
        payload: dict,
        *,
        organization_id: str | None = None,
        site_id: str | None = None,
    ) -> None:
        stale: list[WebSocket] = []
        async with self._lock:
            items = list(self._connections.items())
        for websocket, _scope in items:
            live = await self.refresh(websocket)
            if live is None:
                continue
            async with self._lock:
                scope = dict(self._connections.get(websocket, {}))
            if organization_id is not None and scope.get("organization_id") != str(organization_id):
                continue
            if site_id is not None and scope.get("site_id") != str(site_id):
                continue
            try:
                await websocket.send_json(payload)
            except Exception:
                stale.append(websocket)
        for websocket in stale:
            await self.disconnect(websocket)

    def connection_count(
        self,
        *,
        organization_id: str | None = None,
        site_id: str | None = None,
    ) -> int:
        """Test/ops helper: count sockets, optionally filtered by tenant."""
        count = 0
        for scope in self._connections.values():
            if organization_id is not None and scope.get("organization_id") != str(organization_id):
                continue
            if site_id is not None and scope.get("site_id") != str(site_id):
                continue
            count += 1
        return count


manager = ConnectionManager()
