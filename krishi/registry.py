"""Tiny plug-in registry: decorate a class with @REGISTRY.register("name") and it becomes
selectable from the CLI (--weather-model / --scorer) and from code via REGISTRY.create("name")."""
from __future__ import annotations


class Registry:
    def __init__(self, kind: str):
        self.kind = kind
        self._items: dict = {}

    def register(self, name: str):
        def deco(cls):
            cls.name = name
            self._items[name] = cls
            return cls
        return deco

    def create(self, name: str, **kwargs):
        if name not in self._items:
            raise KeyError(f"Unknown {self.kind} '{name}'. Available: {self.names()}")
        return self._items[name](**kwargs)

    def names(self) -> list[str]:
        return list(self._items)


WEATHER_MODELS = Registry("weather model")
SCORERS = Registry("scorer")
