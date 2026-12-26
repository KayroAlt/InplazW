"""Reloj de la carga: cada registro queda con la fecha en que habría ocurrido."""
from __future__ import annotations

import heapq
from datetime import datetime, timedelta
from itertools import count
from typing import Callable

from django.apps import apps
from django.utils import timezone


class Reloj:
    """Reemplaza `timezone.now` mientras está abierto y ejecuta los sucesos en orden de fecha."""

    def __init__(self, tope: datetime):
        self.tope = tope
        self._actual = tope
        self._cola: list[tuple[datetime, int, Callable[[], None]]] = []
        self._orden = count()

    def ahora(self) -> datetime:
        return self._actual

    def pasar(self, minutos: float) -> None:
        """Adelanta el reloj sin llegar al futuro."""
        self._actual = min(self._actual + timedelta(minutes=minutos), self.tope)

    def en(self, momento: datetime, accion: Callable[[], None]) -> None:
        heapq.heappush(self._cola, (min(momento, self.tope), next(self._orden), accion))

    def correr(self) -> None:
        while self._cola:
            momento, _, accion = heapq.heappop(self._cola)
            self._actual = momento
            accion()

    def __enter__(self) -> Reloj:
        self._original = original = timezone.now
        # Un campo con default=timezone.now guarda la función original: también hay que cambiarla.
        self._campos = [
            campo for modelo in apps.get_models() for campo in modelo._meta.local_fields if campo.default is original
        ]
        for campo in self._campos:
            campo.default = self.ahora
            campo.__dict__["_get_default"] = self.ahora
        timezone.now = self.ahora
        return self

    def __exit__(self, *_exc) -> None:
        timezone.now = self._original
        for campo in self._campos:
            campo.default = self._original
            campo.__dict__["_get_default"] = self._original
