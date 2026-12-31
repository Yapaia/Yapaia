"""Web-Teil: Seite (Ingress), Status, Standbild und MJPEG-Strom.

Bild und Strom gibt es zweimal: unter `/api/…` für die eigene Seite (Ingress,
optional Port 8099 im lokalen Netz) und unter `/yapaia/v1/…` mit Token für die
Integration (Kamera-Entität „Navigationsbild“).
"""

from __future__ import annotations

import asyncio
import json

from aiohttp import web

from . import protokoll
from .guide import Guide

SEITE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Yapaia Guide</title>
<style>html,body{margin:0;height:100%;background:#000}img{width:100%;height:100%;object-fit:contain}</style>
</head><body><img src="api/stream.mjpeg" alt=""></body></html>"""


async def seite(request: web.Request) -> web.Response:
    return web.Response(text=SEITE, content_type="text/html", headers={"Cache-Control": "no-cache"})


async def status(request: web.Request) -> web.Response:
    g: Guide = request.app["guide"]
    return web.json_response({"render_ms": round(g.render_ms, 1), "render_ms_max": round(g.render_ms_max, 1), "zuschauer": g.zuschauer, **g.zustand()})


async def bild(request: web.Request) -> web.Response:
    g: Guide = request.app["guide"]
    jpg = await asyncio.get_running_loop().run_in_executor(None, g.standbild)
    if not jpg:
        return web.Response(status=503)
    return web.Response(body=jpg, content_type="image/jpeg", headers={"Cache-Control": "no-cache"})


async def strom(request: web.Request) -> web.StreamResponse:
    g: Guide = request.app["guide"]
    antwort = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=bild",
                                          "Cache-Control": "no-cache"})
    await antwort.prepare(request)
    g.zuschauen(True)
    loop = asyncio.get_running_loop()
    letztes = None
    try:
        while True:
            jpg = await loop.run_in_executor(None, g.warte_bild, letztes)
            if jpg is letztes or not jpg:
                continue
            letztes = jpg
            await antwort.write(b"--bild\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg)
                                + jpg + b"\r\n")
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        g.zuschauen(False)
    return antwort


def create_app(guide: Guide, ident: protokoll.Identitaet) -> web.Application:
    app = web.Application()
    app["guide"] = guide
    app.router.add_get("/", seite)
    app.router.add_get("/api/status", status)
    for basis in ("/api", protokoll.API):
        app.router.add_get(basis + "/bild.jpg", bild)
        app.router.add_get(basis + "/stream.mjpeg", strom)
    protokoll.einbinden(app, ident)
    return app
