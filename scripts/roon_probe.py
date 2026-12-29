#!/usr/bin/env python3
"""Read-only Roon state probe (MOO/1 over ws://127.0.0.1:9330/api).

Prints Core info (no auth needed) and tries transport:1/zones (needs an
authorized extension token, so Unauthorized is an expected answer).
Run on the Roon Core host.
"""
import asyncio
import json
import sys

import websockets

URL = "ws://127.0.0.1:9330/api"


def request(rid, svc, body=None):
    h = f"MOO/1 REQUEST {svc}\nRequest-Id: {rid}\n"
    payload = b""
    if body is not None:
        payload = json.dumps(body).encode()
        h += f"Content-Length: {len(payload)}\nContent-Type: application/json\n"
    return h.encode() + b"\n" + payload


async def ask(ws, rid, svc, body=None, wait=5):
    await ws.send(request(rid, svc, body))
    for _ in range(6):
        try:
            m = await asyncio.wait_for(ws.recv(), wait)
        except asyncio.TimeoutError:
            break
        text = m.decode(errors="replace") if isinstance(m, bytes) else m
        print(f"{svc} -> {text.replace(chr(10), ' | ')[:2000]}")
        if "COMPLETE" in text:
            break


async def main():
    async with websockets.connect(URL, open_timeout=6, ping_interval=None) as ws:
        await ask(ws, "1", "com.roonlabs.registry:1/info")
        await ask(ws, "2", "com.roonlabs.transport:1/zones")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"probe failed: {exc!r}")
