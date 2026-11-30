"""Common parts of the render engines: errors, the Engine interface, env switches."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from .. import scenejson

ProgressFn = Callable[[float, str], None]


class RenderError(RuntimeError):
    """A scene render failed. The message is for the creator (Hindi + English)."""
    status = 500


class EngineNotAllowed(RenderError):
    """This user may not use this engine (licence / switch)."""
    status = 403
    no_retry = True


class EngineUnavailable(RenderError):
    """The engine cannot run right now (sidecar not configured / not reachable). A fallback may take over."""
    status = 503


class UnsupportedScenes(RenderError):
    status = 422
    no_retry = True


def env_bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


class Engine:
    name = ""
    label = ""
    licence = ""
    types: tuple[str, ...] = ()
    owner_only = False

    def available(self) -> tuple[bool, str]:
        """(ready?, reason when not)."""
        return True, ""

    def unsupported(self, doc: dict) -> list[str]:
        return sorted(t for t in scenejson.types_used(doc) if t not in self.types)

    def require_types(self, doc: dict) -> None:
        bad = self.unsupported(doc)
        if bad:
            raise UnsupportedScenes(
                f"{self.name} engine ये scene types नहीं बना सकता: {', '.join(bad)} — दूसरा engine चुनें "
                f"({self.name} cannot render these scene types: {', '.join(bad)})")

    def render(self, doc: dict, out: Path, on_progress: ProgressFn | None = None) -> Path:  # pragma: no cover
        raise NotImplementedError

    def info(self) -> dict:
        ok, why = self.available()
        return {"name": self.name, "label": self.label, "licence": self.licence, "types": list(self.types),
                "owner_only": self.owner_only, "ready": ok, "reason": why}
