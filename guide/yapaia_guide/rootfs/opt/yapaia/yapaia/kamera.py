"""Bildquelle: MJPEG von Yapaia Vision (mit Token), eine URL oder ein V4L2-Gerät.

Ein Hintergrund-Faden liest fortlaufend und hält nur das NEUESTE Bild –
so wächst nie eine Verzögerung an, auch wenn das Zeichnen kurz länger dauert.
"""

from __future__ import annotations

import logging
import threading
import time
import urllib.request

import cv2
import numpy as np

_LOGGER = logging.getLogger(__name__)


class Kamera:
    def __init__(self) -> None:
        self.quelle: str | None = None
        self.token: str | None = None
        self.bild: np.ndarray | None = None
        self.zeit = 0.0
        self._sperre = threading.Lock()
        self._neu = threading.Event()
        self._halt = threading.Event()
        self._faden: threading.Thread | None = None

    def setzen(self, quelle: str | None, token: str | None = None) -> None:
        if quelle == self.quelle and token == self.token:
            return
        self.anhalten()
        self.quelle, self.token = quelle, token
        if quelle:
            self._halt.clear()
            self._faden = threading.Thread(target=self._lesen, daemon=True)
            self._faden.start()
            _LOGGER.info("Bildquelle: %s", quelle.split("?")[0])

    def anhalten(self) -> None:
        self._halt.set()
        if self._faden:
            self._faden.join(timeout=3)
        self._faden = None

    @property
    def lebt(self) -> bool:
        return self.bild is not None and time.monotonic() - self.zeit < 3

    def neues_bild(self, timeout: float) -> bool:
        """Warten, bis ein neues Bild da ist (oder Zeit um)."""
        da = self._neu.wait(timeout)
        self._neu.clear()
        return da

    def holen(self) -> np.ndarray | None:
        with self._sperre:
            return None if self.bild is None else self.bild

    def _ablegen(self, bild: np.ndarray) -> None:
        with self._sperre:
            self.bild, self.zeit = bild, time.monotonic()
        self._neu.set()

    def _lesen(self) -> None:
        while not self._halt.is_set():
            try:
                if self.quelle.startswith("http"):
                    self._mjpeg()
                else:
                    self._geraet()
            except Exception as err:  # Netz weg, Gerät gezogen …
                _LOGGER.debug("Bildquelle: %s", err)
            self._halt.wait(2)

    def _mjpeg(self) -> None:
        kopf = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        with urllib.request.urlopen(urllib.request.Request(self.quelle, headers=kopf), timeout=10) as r:
            puffer = b""
            while not self._halt.is_set():
                stueck = r.read(65536)
                if not stueck:
                    return
                puffer += stueck
                ende = puffer.rfind(b"\xff\xd9")
                if ende < 0:
                    continue
                anfang = puffer.rfind(b"\xff\xd8", 0, ende)
                if anfang >= 0:
                    bild = cv2.imdecode(np.frombuffer(puffer[anfang:ende + 2], np.uint8), cv2.IMREAD_COLOR)
                    if bild is not None:
                        self._ablegen(bild)
                puffer = puffer[ende + 2:]

    def _geraet(self) -> None:
        cap = cv2.VideoCapture(self.quelle)
        try:
            while not self._halt.is_set():
                ok, bild = cap.read()
                if not ok:
                    return
                self._ablegen(bild)
        finally:
            cap.release()
