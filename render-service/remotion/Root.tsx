import React from 'react';
import { Composition } from 'remotion';
import type { CalculateMetadataFunction } from 'remotion';
import type { SceneDoc } from '../shared/scene';
import { SceneVideo } from './SceneVideo';

type Props = { scene: SceneDoc };

const EMPTY: SceneDoc = {
  version: 1,
  video: {
    w: 1080, h: 1920, fps: 30, duration: 2, bg: '#0B0B0F',
    brand: {
      logo_pos: 'tr',
      colors: { primary: '#FFD400', secondary: '#FFFFFF', accent: '#FF3B30', bg: '#0B0B0F', text: '#FFFFFF' },
      fonts: { heading: 'Mukta', body: 'Hind' },
    },
  },
  audio: {},
  scenes: [],
};

// size, fps and length come from the scene JSON itself
const calculateMetadata: CalculateMetadataFunction<Props> = ({ props }) => {
  const v = props.scene.video;
  return { durationInFrames: Math.max(1, Math.round(v.duration * v.fps)), fps: v.fps, width: v.w, height: v.h };
};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="VividoraScene"
    component={SceneVideo}
    durationInFrames={60}
    fps={30}
    width={1080}
    height={1920}
    defaultProps={{ scene: EMPTY }}
    calculateMetadata={calculateMetadata}
  />
);
