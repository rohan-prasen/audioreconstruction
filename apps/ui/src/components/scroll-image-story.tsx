import { useRef, useSyncExternalStore, type ReactNode } from "react";
import {
  motion,
  useMotionTemplate,
  useScroll,
  useSpring,
  useTransform,
  type MotionValue,
} from "motion/react";

export type ScrollImage = {
  src: string;
  frames: [number, number, number, number][];
};

type Chapter = {
  id: string;
  detail: string;
  progress: [number, number, number, number];
};

type ScrollImageStoryProps = {
  headline: string;
  chapters: Chapter[];
  images: ScrollImage[];
  background: ReactNode;
  staticMotion: boolean;
};

const SPIRAL_TURNS = 10;

/**
 * Multi-loop logarithmic (golden-style) spiral, inner pole first so it draws
 * outward from the center dot. Growth is derived from the loop count so all
 * SPIRAL_TURNS stay visible and gently widening inside the viewBox.
 */
function goldenSpiralPath(): string {
  const innerRadius = 3.5;
  const outerRadius = 90;
  const thetaEnd = SPIRAL_TURNS * 2 * Math.PI;
  const growth = Math.log(outerRadius / innerRadius) / thetaEnd;
  const steps = SPIRAL_TURNS * 160;
  let path = "";
  for (let i = 0; i <= steps; i += 1) {
    const theta = (i / steps) * thetaEnd;
    const radius = innerRadius * Math.exp(growth * theta);
    const x = (radius * Math.cos(theta)).toFixed(2);
    const y = (radius * Math.sin(theta)).toFixed(2);
    path += `${i === 0 ? "M" : "L"}${x} ${y} `;
  }
  return path.trim();
}

const SPIRAL_PATH = goldenSpiralPath();

function FloatingImage({ image, progress }: { image: ScrollImage; progress: MotionValue<number> }) {
  const stops = image.frames.map((_, index) => index / (image.frames.length - 1));
  const x = useTransform(
    progress,
    stops,
    image.frames.map(([x]) => `${(x - 0.5) * 100}vw`),
  );
  const y = useTransform(
    progress,
    stops,
    image.frames.map(([, y]) => `${(y - 0.5) * 100}svh`),
  );
  const scale = useTransform(
    progress,
    stops,
    image.frames.map(([, , width]) => 2 * width),
  );
  const opacity = useTransform(
    progress,
    stops,
    image.frames.map(([, , , alpha]) => alpha),
  );

  return (
    <motion.img
      src={image.src}
      alt=""
      decoding="async"
      data-story-object
      className="pointer-events-none absolute top-1/2 left-1/2 h-auto w-[max(50vw,36svh)] max-w-none select-none"
      style={{ translate: "-50% -50%", x, y, scale, opacity }}
    />
  );
}

/**
 * Closing beat: a golden-ratio Fibonacci spiral seeded from a center dot, drawn
 * outward across the scroll, then zoomed into its pole so the Prism is left clean.
 */
function GoldenSpiralClosing({ progress }: { progress: MotionValue<number> }) {
  // Draw begins at 40% scroll and stretches across the story for a slow, smooth reveal;
  // the pole only zooms out into clean Prism in the final stretch.
  const opacity = useTransform(progress, [0.4, 0.46, 0.945, 0.99], [0, 1, 1, 0]);
  const scale = useTransform(progress, [0.945, 1], [1, 3.6]);
  const rotate = useTransform(progress, [0.4, 0.92], [12, 0]);
  const pathLength = useTransform(progress, [0.4, 0.92], [0, 1]);

  return (
    <motion.div
      aria-hidden="true"
      data-story-closing-mark
      className="pointer-events-none absolute top-1/2 left-1/2 aspect-square w-[min(78vmin,44rem)]"
      style={{ x: "-50%", y: "-50%", opacity, scale }}
    >
      <motion.svg
        viewBox="-100 -100 200 200"
        className="h-full w-full overflow-visible text-[#faf1e5] [filter:drop-shadow(0_0_7px_rgba(250,241,229,0.16))]"
        style={{ rotate }}
      >
        <motion.path
          d={SPIRAL_PATH}
          fill="none"
          stroke="currentColor"
          strokeOpacity={0.32}
          strokeWidth={1.1}
          strokeLinecap="round"
          style={{ pathLength }}
        />
        <circle cx="0" cy="0" r="2.6" fill="currentColor" fillOpacity={0.5} />
      </motion.svg>
    </motion.div>
  );
}

function HeadlineWord({
  word,
  index,
  progress,
}: {
  word: string;
  index: number;
  progress: MotionValue<number>;
}) {
  const start = 0.02 + index * 0.012;
  const end = 0.775 + index * 0.006;
  const y = useTransform(
    progress,
    [start, start + 0.055, end, end + 0.06],
    ["110%", "0%", "0%", "-110%"],
  );

  return (
    <span className="inline-block overflow-hidden align-bottom">
      <motion.span className="block" style={{ y }}>
        {word}
      </motion.span>
    </span>
  );
}

function ChapterCaption({
  chapter,
  progress,
}: {
  chapter: Chapter;
  progress: MotionValue<number>;
}) {
  const opacity = useTransform(progress, chapter.progress, [0, 1, 1, 0]);

  return (
    <motion.p className="col-start-1 row-start-1" style={{ opacity }}>
      {chapter.detail}
    </motion.p>
  );
}

const headlineClass =
  "font-display text-[clamp(2.1rem,7.15vw,7.5rem)] leading-[1.04] font-medium tracking-[-0.055em] text-balance";

const subscribeToHydration = () => () => {};

function AnimatedImageStory({
  headline,
  chapters,
  images,
  background,
}: Omit<ScrollImageStoryProps, "staticMotion">) {
  const runway = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: runway,
    offset: ["start start", "end end"],
  });
  // Spring-smooth the scroll offset so every scroll-linked value glides like the
  // Framer-built reference instead of snapping 1:1 to raw wheel deltas.
  const progress = useSpring(scrollYProgress, {
    stiffness: 100,
    damping: 30,
    mass: 0.5,
    restDelta: 0.0005,
  });
  const frameInset = useTransform(progress, [0, 0.115, 0.955, 0.99375], [1, 0, 0, 1]);
  const frameRadius = useTransform(frameInset, [0, 1], [0, 16]);
  const sideInset = useMotionTemplate`calc(max(clamp(16px, 3vw, 24px), 50% - 560px) * ${frameInset})`;
  const bottomInset = useMotionTemplate`calc(clamp(24px, 4vw, 36px) * ${frameInset})`;
  const clipPath = useMotionTemplate`inset(calc(88px * ${frameInset}) ${sideInset} ${bottomInset} ${sideInset} round ${frameRadius}px)`;
  const foregroundOpacity = useTransform(progress, [0.84, 0.89], [1, 0]);

  return (
    <div ref={runway} className="relative h-[500svh]" data-story-runway>
      {chapters.map(({ id, progress }) => (
        <span
          key={id}
          id={id}
          aria-hidden="true"
          className="pointer-events-none absolute left-0 scroll-mt-4"
          style={{ top: `${((progress[1] + progress[2]) / 2) * 80}%` }}
        />
      ))}
      <motion.div
        data-story-stage
        className="sticky top-0 isolate grid h-svh w-full place-items-center overflow-clip bg-[#050507] px-5 text-[#faf1e5]"
        style={{ clipPath }}
      >
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {background}
        </div>
        <GoldenSpiralClosing progress={progress} />
        <motion.div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{ opacity: foregroundOpacity }}
        >
          {images.map((image) => (
            <FloatingImage key={image.src} image={image} progress={progress} />
          ))}
        </motion.div>

        <motion.div
          className="relative z-10 w-full text-center [text-shadow:0_1px_12px_#100d13,0_2px_32px_#100d13]"
          style={{ opacity: foregroundOpacity }}
        >
          <h2 className={headlineClass}>
            <span className="sr-only">{headline}</span>
            <span aria-hidden="true">
              {headline.split(" ").map((word, index) => (
                <span key={index}>
                  <HeadlineWord word={word} index={index} progress={progress} />{" "}
                </span>
              ))}
            </span>
          </h2>
          <div className="absolute inset-x-0 top-full mx-auto mt-6 grid max-w-[48ch] px-4 text-sm leading-relaxed text-[#f5e4d1] sm:text-base">
            {chapters.map((chapter) => (
              <ChapterCaption key={chapter.id} chapter={chapter} progress={progress} />
            ))}
          </div>
        </motion.div>
      </motion.div>
    </div>
  );
}

export function ScrollImageStory({
  headline,
  chapters,
  images,
  background,
  staticMotion,
}: ScrollImageStoryProps) {
  const hydrated = useSyncExternalStore(
    subscribeToHydration,
    () => true,
    () => false,
  );
  if (hydrated && !staticMotion) {
    return (
      <AnimatedImageStory
        headline={headline}
        chapters={chapters}
        images={images}
        background={background}
      />
    );
  }

  return (
    <div className="bg-[#100d13] px-6 py-16 text-center text-[#faf1e5] sm:px-12">
      <h2 className={headlineClass}>{headline}</h2>
      <div
        aria-hidden="true"
        className="mx-auto my-10 grid max-w-4xl grid-cols-4 items-center gap-5 sm:grid-cols-8"
      >
        {images.map(({ src }) => (
          <img
            key={src}
            src={src}
            alt=""
            loading="lazy"
            decoding="async"
            className="mx-auto max-h-24 object-contain"
          />
        ))}
      </div>
      <div className="mx-auto max-w-2xl space-y-5 text-sm leading-relaxed text-[#f5e4d1] sm:text-base">
        {chapters.map(({ id, detail }) => (
          <p key={id} id={id} className="scroll-mt-24">
            {detail}
          </p>
        ))}
      </div>
    </div>
  );
}
