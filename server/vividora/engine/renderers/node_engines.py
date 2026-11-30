"""The two engines that run in the Node render sidecar: Revideo (default, MIT) and Remotion (owner only)."""

from __future__ import annotations

from pathlib import Path

from .. import scenejson
from .base import Engine, EngineUnavailable, ProgressFn, env_bool
from .sidecar import SidecarClient, service_url

ALL_TYPES = scenejson.SCENE_TYPES
# model3d needs the sidecar's headless three.js module (render-service/lib/model3d.mjs): only with MODEL3D_SIDECAR=1,
# otherwise a model3d video goes to Blender (BLENDER_BIN) or the FFmpeg snapshot fallback
NO_3D_TYPES = tuple(t for t in ALL_TYPES if t != "model3d")


class SidecarEngine(Engine):
    def __init__(self, client: SidecarClient | None = None):
        self._client = client

    @property
    def client(self) -> SidecarClient:
        return self._client or SidecarClient()

    @property
    def types(self) -> tuple[str, ...]:  # type: ignore[override]
        return ALL_TYPES if env_bool("MODEL3D_SIDECAR") else NO_3D_TYPES

    def available(self) -> tuple[bool, str]:
        if not (self._client.url if self._client else service_url()):
            return False, "RENDER_SERVICE_URL सेट नहीं (render sidecar not configured)"
        return True, ""

    def render(self, doc: dict, out: Path, on_progress: ProgressFn | None = None) -> Path:
        ok, why = self.available()
        if not ok:
            raise EngineUnavailable(why)
        self.require_types(doc)
        return self.client.run(self.name, doc, Path(out), on_progress)


class RevideoEngine(SidecarEngine):
    name = "revideo"
    label = "Revideo (default)"
    licence = "MIT — सबके लिए मुफ़्त, commercial भी (free for everyone, commercial use included)"


class RemotionEngine(SidecarEngine):
    name = "remotion"
    label = "Remotion (सिर्फ़ owner)"
    licence = ("Remotion License — अकेले व्यक्ति / 3 लोगों तक की company के लिए मुफ़्त; 4+ लोगों की company को "
               "Company License चाहिए (free for individuals; companies of 4+ people need a Company License)")
    owner_only = True

    def available(self) -> tuple[bool, str]:
        if not env_bool("REMOTION_ENABLED"):
            return False, "REMOTION_ENABLED=1 नहीं है (Remotion is switched off)"
        return super().available()
