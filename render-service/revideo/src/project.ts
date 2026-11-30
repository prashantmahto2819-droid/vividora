// Revideo project (MIT) — one scene that plays the whole scene JSON. The sidecar passes the prepared scene
// as the `scene` variable: renderVideo({projectFile, variables: {scene}}). Size comes from renderVideo's
// `dimensions`; Revideo renders at the project's fps (30) — the Python side warns when the JSON asks otherwise.
import { makeProject } from '@revideo/core';
import main from './main?scene';

export default makeProject({
  scenes: [main],
  settings: {
    shared: { size: { x: 1080, y: 1920 } },
    rendering: { fps: 30 },
  },
} as any);
