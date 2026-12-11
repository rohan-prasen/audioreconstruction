"use client";

import * as React from "react";
import { cn } from "@workspace/ui/lib/utils";

// A canvas pixel-grid card in the React Bits PixelCard spirit: a subtle field
// of small graphite squares reveals with staggered per-pixel delays, shimmers
// at rest, and fades away. The pixels sit strictly BEHIND the card content
// (never over the text), so commands and labels stay crisp.
//
// Pass `active` to keep a card's pixels permanently revealed (the install deck
// keeps its first card active by default; the rest reveal on hover/focus, so
// at most two cards are ever pixelated at once). Under prefers-reduced-motion
// an active card draws a single static field and hover animation is skipped.

class Pixel {
  private ctx: CanvasRenderingContext2D;
  private x: number;
  private y: number;
  private color: string;
  private speed: number;
  private size = 0;
  private sizeStep = Math.random() * 0.4;
  private minSize = 0.5;
  private maxSizeInteger = 2;
  private maxSize: number;
  private delay: number;
  private counter = 0;
  private counterStep: number;
  isIdle = false;
  private isReverse = false;
  private isShimmer = false;

  constructor(
    canvas: HTMLCanvasElement,
    ctx: CanvasRenderingContext2D,
    x: number,
    y: number,
    color: string,
    speed: number,
    delay: number,
  ) {
    this.ctx = ctx;
    this.x = x;
    this.y = y;
    this.color = color;
    this.speed = rand(0.1, 0.9) * speed;
    this.maxSize = rand(this.minSize, this.maxSizeInteger);
    this.delay = delay;
    this.counterStep = Math.random() * 4 + (canvas.width + canvas.height) * 0.01;
  }

  private draw() {
    const centerOffset = this.maxSizeInteger * 0.5 - this.size * 0.5;
    this.ctx.fillStyle = this.color;
    this.ctx.fillRect(this.x + centerOffset, this.y + centerOffset, this.size, this.size);
  }

  appear() {
    this.isIdle = false;
    if (this.counter <= this.delay) {
      this.counter += this.counterStep;
      return;
    }
    if (this.size >= this.maxSize) this.isShimmer = true;
    if (this.isShimmer) this.shimmer();
    else this.size += this.sizeStep;
    this.draw();
  }

  disappear() {
    this.isShimmer = false;
    this.counter = 0;
    if (this.size <= 0) {
      this.isIdle = true;
      return;
    }
    this.size -= 0.1;
    this.draw();
  }

  // Snap fully visible in one frame (reduced-motion static field).
  show() {
    this.counter = this.delay + 1;
    this.size = this.maxSize;
    this.draw();
  }

  private shimmer() {
    if (this.size >= this.maxSize) this.isReverse = true;
    else if (this.size <= this.minSize) this.isReverse = false;
    if (this.isReverse) this.size -= this.speed;
    else this.size += this.speed;
  }
}

function rand(min: number, max: number) {
  return Math.random() * (max - min) + min;
}

function effectiveSpeed(value: number, reducedMotion: boolean) {
  const throttle = 0.001;
  if (value <= 0 || reducedMotion) return 0;
  if (value >= 100) return 100 * throttle;
  return value * throttle;
}

export function PixelCard({
  children,
  className,
  fieldClassName,
  gap = 5,
  speed = 35,
  colors = "#3a3d44,#2b2e35,#4a4e57",
  noFocus = false,
  active = false,
}: {
  children?: React.ReactNode;
  className?: string;
  /** Extra classes on the pixel-field canvas, e.g. to nudge its alignment. */
  fieldClassName?: string;
  /** Pixel grid spacing in px. */
  gap?: number;
  /** Shimmer speed (0–100). */
  speed?: number;
  /** Comma-separated pixel colors. */
  colors?: string;
  /** Skip keyboard-focus trigger (hover only). */
  noFocus?: boolean;
  /** Keep pixels permanently revealed (no hover needed). */
  active?: boolean;
}) {
  const containerRef = React.useRef<HTMLDivElement>(null);
  const canvasRef = React.useRef<HTMLCanvasElement>(null);
  const glowRef = React.useRef<HTMLDivElement>(null);
  const pixelsRef = React.useRef<Pixel[]>([]);
  const frameRef = React.useRef<number>(0);
  const prevTimeRef = React.useRef<number>(0);

  React.useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const colorList = colors.split(",").map((c) => c.trim());

    const animate = (method: "appear" | "disappear") => {
      frameRef.current = requestAnimationFrame(() => animate(method));
      const now = performance.now();
      if (now - prevTimeRef.current < 1000 / 60) return;
      prevTimeRef.current = now;

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      let allIdle = true;
      for (const pixel of pixelsRef.current) {
        pixel[method]();
        if (!pixel.isIdle) allIdle = false;
      }
      if (method === "disappear" && allIdle) {
        cancelAnimationFrame(frameRef.current);
      }
    };

    const start = (method: "appear" | "disappear") => {
      cancelAnimationFrame(frameRef.current);
      prevTimeRef.current = performance.now();
      animate(method);
    };

    const drawStatic = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const pixel of pixelsRef.current) pixel.show();
    };

    const build = () => {
      const rect = container.getBoundingClientRect();
      const width = Math.floor(rect.width);
      const height = Math.floor(rect.height);
      canvas.width = width;
      canvas.height = height;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;

      const pixels: Pixel[] = [];
      const effSpeed = effectiveSpeed(speed, reducedMotion);
      for (let x = 0; x < width; x += gap) {
        for (let y = 0; y < height; y += gap) {
          const color = colorList[Math.floor(Math.random() * colorList.length)]!;
          // Reveal delay grows with distance from the bottom-left origin so
          // pixels wash in diagonally rather than all at once.
          const delay = reducedMotion ? 0 : Math.hypot(x, height - y);
          pixels.push(new Pixel(canvas, ctx, x, y, color, effSpeed, delay));
        }
      }
      pixelsRef.current = pixels;

      if (active) {
        if (reducedMotion) drawStatic();
        else start("appear");
      }
    };

    const onEnter = () => !active && start("appear");
    const onLeave = () => !active && start("disappear");
    const onFocus = (e: FocusEvent) => {
      if (active || noFocus || e.currentTarget !== e.target) return;
      start("appear");
    };
    const onBlur = (e: FocusEvent) => {
      if (active || noFocus || e.currentTarget !== e.target) return;
      start("disappear");
    };

    // Cursor-follow glow, clipped inside the card by the pixel/glow layer.
    const glow = glowRef.current;
    const onMove = (e: PointerEvent) => {
      if (!glow) return;
      const r = container.getBoundingClientRect();
      glow.style.left = `${e.clientX - r.left}px`;
      glow.style.top = `${e.clientY - r.top}px`;
    };
    const onGlowEnter = () => {
      if (glow) glow.style.opacity = "1";
    };
    const onGlowLeave = () => {
      if (glow) glow.style.opacity = "0";
    };

    build();
    container.addEventListener("pointermove", onMove);
    container.addEventListener("pointerenter", onGlowEnter);
    container.addEventListener("pointerleave", onGlowLeave);
    if (!active && !reducedMotion) {
      container.addEventListener("mouseenter", onEnter);
      container.addEventListener("mouseleave", onLeave);
      container.addEventListener("focus", onFocus);
      container.addEventListener("blur", onBlur);
    }
    const resize = new ResizeObserver(build);
    resize.observe(container);

    return () => {
      cancelAnimationFrame(frameRef.current);
      container.removeEventListener("pointermove", onMove);
      container.removeEventListener("pointerenter", onGlowEnter);
      container.removeEventListener("pointerleave", onGlowLeave);
      container.removeEventListener("mouseenter", onEnter);
      container.removeEventListener("mouseleave", onLeave);
      container.removeEventListener("focus", onFocus);
      container.removeEventListener("blur", onBlur);
      resize.disconnect();
    };
  }, [gap, speed, colors, noFocus, active]);

  return (
    <div
      ref={containerRef}
      className={cn("group relative", className)}
      tabIndex={noFocus || active ? undefined : 0}
    >
      {/* Pixels + cursor glow, clipped to the card's rounded shape so nothing
          bleeds outside the card. Pointer-transparent so content stays
          clickable and child tooltips can overflow the card edge. */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit]">
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          className={cn("absolute inset-0 z-0", fieldClassName)}
        />
        <div
          ref={glowRef}
          aria-hidden="true"
          className="absolute h-40 w-40 -translate-x-1/2 -translate-y-1/2 rounded-full opacity-0 blur-2xl transition-opacity duration-300 ease-out"
          style={{
            background:
              "radial-gradient(circle, color-mix(in srgb, var(--signal) 42%, transparent) 0%, transparent 70%)",
          }}
        />
      </div>
      <div className="relative z-10 h-full">{children}</div>
    </div>
  );
}
