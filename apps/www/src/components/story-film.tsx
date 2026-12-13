import Prism from "@workspace/ui/components/Prism";
import { ScrollImageStory, type ScrollImage } from "@workspace/ui/components/scroll-image-story";
import { useReducedMotion } from "@workspace/ui/hooks/use-reduced-motion";

import { useAnimationPaused } from "@/components/landing-interactive";
import { LISTENING_SCENES } from "@/lib/site";

// Amber, vermilion, deep ember — the warm listening-room ramp. No cool hues.
const PRISM_BRAND_COLORS = ["#f0a024", "#d94e1f", "#7a1f10"];

// Center X, center Y, width, and opacity measured every 1/16 of the reference scroll.
const images: ScrollImage[] = [
  {
    src: "/assets/hi-fi/turntable.webp",
    frames: [
      [0.44, 0.46, 0.06, 0],
      [0.42, 0.45, 0.08, 0.3],
      [0.34, 0.4, 0.14, 0.86],
      [0.24, 0.33, 0.25, 1],
      [-0.04, 0.15, 0.51, 0.07],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
    ],
  },
  {
    src: "/assets/hi-fi/phones.webp",
    frames: [
      [0.55, 0.53, 0.04, 0],
      [0.56, 0.54, 0.04, 0.16],
      [0.59, 0.56, 0.07, 0.66],
      [0.63, 0.58, 0.1, 0.9],
      [0.67, 0.61, 0.13, 0.97],
      [0.76, 0.67, 0.21, 1],
      [1.08, 0.87, 0.46, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
    ],
  },
  {
    src: "/assets/hi-fi/portable.webp",
    frames: [
      [0.47, 0.54, 0.03, 0],
      [0.46, 0.54, 0.03, 0.07],
      [0.45, 0.55, 0.04, 0.46],
      [0.43, 0.57, 0.06, 0.77],
      [0.42, 0.59, 0.07, 0.83],
      [0.4, 0.61, 0.09, 0.91],
      [0.36, 0.65, 0.13, 0.98],
      [0.28, 0.74, 0.2, 1],
      [-0.04, 1.08, 0.49, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
    ],
  },
  {
    src: "/assets/hi-fi/dac.webp",
    frames: [
      [0.53, 0.47, 0.03, 0],
      [0.54, 0.47, 0.03, 0.02],
      [0.55, 0.46, 0.04, 0.3],
      [0.56, 0.45, 0.05, 0.62],
      [0.57, 0.44, 0.06, 0.7],
      [0.58, 0.43, 0.07, 0.77],
      [0.6, 0.41, 0.08, 0.84],
      [0.62, 0.39, 0.1, 0.91],
      [0.67, 0.34, 0.14, 0.99],
      [0.78, 0.24, 0.24, 1],
      [1.23, -0.17, 0.62, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
    ],
  },
  {
    src: "/assets/hi-fi/amp.webp",
    frames: [
      [0.47, 0.5, 0.02, 0],
      [0.46, 0.5, 0.02, 0],
      [0.46, 0.5, 0.03, 0.17],
      [0.45, 0.49, 0.04, 0.45],
      [0.44, 0.49, 0.04, 0.56],
      [0.43, 0.49, 0.05, 0.63],
      [0.42, 0.49, 0.05, 0.7],
      [0.41, 0.49, 0.06, 0.77],
      [0.39, 0.49, 0.08, 0.85],
      [0.35, 0.49, 0.1, 0.92],
      [0.3, 0.48, 0.15, 0.99],
      [0.17, 0.47, 0.24, 1],
      [-0.32, 0.42, 0.6, 0],
      [0.5, 0.5, 0, 0],
      [0.5, 0.5, 0, 0],
      [-0.38, 0.41, 0.65, 0],
      [0.16, 0.47, 0.25, 0],
    ],
  },
  {
    src: "/assets/hi-fi/speaker.webp",
    frames: [
      [0.52, 0.47, 0.02, 0],
      [0.52, 0.47, 0.03, 0],
      [0.52, 0.46, 0.03, 0.03],
      [0.53, 0.46, 0.03, 0.21],
      [0.53, 0.45, 0.04, 0.42],
      [0.53, 0.45, 0.04, 0.49],
      [0.54, 0.44, 0.05, 0.57],
      [0.54, 0.43, 0.06, 0.64],
      [0.55, 0.42, 0.06, 0.71],
      [0.56, 0.41, 0.08, 0.78],
      [0.57, 0.38, 0.1, 0.85],
      [0.59, 0.35, 0.12, 0.92],
      [0.63, 0.3, 0.17, 0.99],
      [0.7, 0.19, 0.27, 1],
      [0.9, -0.14, 0.56, 0],
      [0.69, 0.2, 0.26, 0],
      [0.59, 0.35, 0.13, 0],
    ],
  },
  {
    src: "/assets/hi-fi/sub.webp",
    frames: [
      [0.48, 0.47, 0.01, 0],
      [0.48, 0.47, 0.01, 0],
      [0.48, 0.47, 0.02, 0],
      [0.48, 0.46, 0.02, 0],
      [0.48, 0.46, 0.02, 0.1],
      [0.47, 0.45, 0.02, 0.25],
      [0.47, 0.45, 0.03, 0.43],
      [0.47, 0.45, 0.03, 0.5],
      [0.47, 0.44, 0.03, 0.57],
      [0.46, 0.43, 0.04, 0.65],
      [0.45, 0.42, 0.04, 0.72],
      [0.45, 0.4, 0.05, 0.79],
      [0.43, 0.38, 0.06, 0.85],
      [0.42, 0.36, 0.08, 0.92],
      [0.39, 0.31, 0.1, 0.98],
      [0.4, 0.33, 0.09, 0.72],
      [0.45, 0.4, 0.05, 0],
    ],
  },
  {
    src: "/assets/hi-fi/sub2.webp",
    frames: [
      [0.52, 0.51, 0.02, 0],
      [0.53, 0.51, 0.02, 0],
      [0.53, 0.51, 0.02, 0],
      [0.53, 0.51, 0.02, 0],
      [0.54, 0.51, 0.02, 0],
      [0.54, 0.51, 0.03, 0],
      [0.54, 0.51, 0.03, 0.11],
      [0.55, 0.51, 0.03, 0.27],
      [0.55, 0.51, 0.03, 0.44],
      [0.56, 0.51, 0.04, 0.51],
      [0.56, 0.51, 0.04, 0.58],
      [0.57, 0.51, 0.05, 0.65],
      [0.58, 0.52, 0.05, 0.72],
      [0.59, 0.52, 0.06, 0.78],
      [0.61, 0.52, 0.07, 0.84],
      [0.61, 0.52, 0.08, 0.75],
      [0.57, 0.51, 0.05, 0],
    ],
  },
];

const chapters = [
  {
    id: LISTENING_SCENES[0].id,
    detail:
      "A record sleeve opened into a room full of brass and dancers. The feeling came from how deeply people listened.",
    progress: [0.09, 0.14, 0.24, 0.31],
  },
  {
    id: LISTENING_SCENES[1].id,
    detail:
      "Carry a pocket library of MP3s. On the metro, plug in a USB-C DAC and reconstruct a favorite track into FLAC.",
    progress: [0.31, 0.36, 0.55, 0.62],
  },
  {
    id: LISTENING_SCENES[2].id,
    detail:
      "Play that same 44.1 kHz, 16-bit stereo FLAC through your home amplifier and speakers. The file is yours to keep.",
    progress: [0.62, 0.67, 0.89, 0.96],
  },
] satisfies Parameters<typeof ScrollImageStory>[0]["chapters"];

export function StoryFilm() {
  const reducedMotion = useReducedMotion();
  const paused = useAnimationPaused();

  return (
    <ScrollImageStory
      headline="The music stays the same."
      chapters={chapters}
      images={images}
      background={
        <>
          <div className="h-full w-full opacity-90">
            <Prism
              colors={PRISM_BRAND_COLORS}
              animationType="rotate"
              timeScale={0.5}
              height={3.5}
              baseWidth={5.5}
              scale={3.6}
              colorFrequency={1.15}
              noise={0}
              glow={0.78}
              saturation={1.2}
              resolution={0.5}
              interactive={false}
              intro
              lightMode={false}
            />
          </div>
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_78%_68%_at_50%_45%,rgba(5,5,7,0.28)_0%,rgba(5,5,7,0.48)_72%,rgba(5,5,7,0.76)_100%)]" />
          <div className="story-scroll-cue pointer-events-none absolute inset-x-0 bottom-10 flex flex-col items-center gap-2 text-[#faf1e5]/80">
            <span className="font-mono text-[11px]">Keep scrolling</span>
            <span className="text-base leading-none" aria-hidden="true">
              ↓
            </span>
          </div>
        </>
      }
      staticMotion={reducedMotion || paused}
    />
  );
}
