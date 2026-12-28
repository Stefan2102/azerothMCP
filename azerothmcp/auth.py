#!/usr/bin/env python3
#
# This file is part of the AzerothCore Project. See AUTHORS file for Copyright information
#
# This program is free software; you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation; either version 2 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with
# this program. If not, see <http://www.gnu.org/licenses/>.
#
"""
API Key authentication middleware for AzerothCore MCP Server.

Validates requests using a static Bearer token (API key) supplied via the
Authorization header:  Authorization: Bearer <api_key>
"""

import hmac
from starlette.datastructures import Headers
from starlette.responses import JSONResponse


class ApiKeyMiddleware:
    """ASGI middleware that enforces a static API key on every request.

    It hands the connection over untouched: wrapping the response would break
    the event stream, which stays open until the client disconnects.
    """

    def __init__(self, app, api_key: str) -> None:
        self._app = app
        self._api_key = api_key.encode()

    async def __call__(self, scope, receive, send) -> None:
        rejection = self._reject(scope) if scope["type"] == "http" else None
        await (rejection or self._app)(scope, receive, send)

    def _reject(self, scope) -> JSONResponse | None:
        auth_header = Headers(scope=scope).get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                {"error": "Unauthorized", "detail": "Missing or invalid Authorization header. Use: Authorization: Bearer <api_key>"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )

        provided_key = auth_header[len("Bearer "):]
        if not hmac.compare_digest(provided_key.encode(), self._api_key):
            return JSONResponse(
                {"error": "Forbidden", "detail": "Invalid API key."},
                status_code=403,
            )
        return None
