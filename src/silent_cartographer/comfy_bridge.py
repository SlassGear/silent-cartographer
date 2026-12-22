"""Studio ownership and Studio/Native mode gate for a managed ComfyUI server (same ownership scheme as SG-01 Rift Frame)."""

from __future__ import annotations

import asyncio
import hmac
import os
import signal


def install_bridge(server, identity: str, key: str):
    """Install aiohttp middleware gating /prompt between Studio mode and Native ComfyUI mode."""
    from aiohttp import web

    admission = asyncio.Lock()
    mode = "studio"

    def matches(value: object) -> bool:
        return isinstance(value, str) and hmac.compare_digest(value, key)

    @web.middleware
    async def prompt_gate(request, handler):
        if request.method != "POST" or request.path not in ("/prompt", "/api/prompt"):
            return await handler(request)
        async with admission:
            authorized = matches(request.headers.get("X-Silent-Cartographer-Key"))
            if mode == "shutdown" or (mode == "studio") != authorized:
                return web.json_response(
                    {"error": "Switch between Studio and Native mode from The Silent Cartographer"},
                    status=409,
                )
            return await handler(request)

    def busy() -> bool:
        return any(server.prompt_queue.get_current_queue())

    async def get_identity(_):
        return web.json_response({"instance": identity, "mode": mode})

    async def set_mode(request):
        nonlocal mode
        data = await request.json()
        desired = data.get("mode")
        if not matches(data.get("key")) or desired not in ("studio", "native"):
            return web.json_response({"error": "Not an owned Studio request"}, status=403)
        async with admission:
            if desired != mode and busy():
                return web.json_response({"error": "Wait for the current ComfyUI queue to drain"}, status=409)
            mode = desired
            return web.json_response({"mode": mode})

    async def shutdown(request):
        nonlocal mode
        data = await request.json()
        if not matches(data.get("key")):
            return web.json_response({"error": "Not an owned Studio request"}, status=403)
        async with admission:
            mode = "shutdown"
            asyncio.get_running_loop().call_later(0.2, lambda: os.kill(os.getpid(), signal.SIGTERM))
            return web.json_response({"closing": True})

    server.app.middlewares.append(prompt_gate)
    server.app.router.add_get("/silent-cartographer/identity", get_identity)
    server.app.router.add_post("/silent-cartographer/mode", set_mode)
    server.app.router.add_post("/silent-cartographer/shutdown", shutdown)
    return server
