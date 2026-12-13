import { flushSync } from "react-dom";

export interface ThemeRevealOrigin {
  x: number;
  y: number;
}

const FEATHER_PX = 240;

/**
 * Triggers an easy-going feathered radial blur theme reveal originating from
 * the clicked toggle (or top-right fallback for keyboard shortcuts) using the
 * View Transitions API + CSS @property --reveal-r radial gradient mask.
 */
export function triggerThemeReveal(applyTheme: () => void, origin?: ThemeRevealOrigin) {
  if (typeof window === "undefined" || typeof document === "undefined") {
    applyTheme();
    return;
  }

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (prefersReducedMotion || typeof document.startViewTransition !== "function") {
    applyTheme();
    return;
  }

  const x = origin?.x ?? window.innerWidth - 72;
  const y = origin?.y ?? 28;
  const maxX = Math.max(x, window.innerWidth - x);
  const maxY = Math.max(y, window.innerHeight - y);
  const endRadius = Math.hypot(maxX, maxY) + FEATHER_PX;

  const root = document.documentElement;
  if (root.classList.contains("theme-reveal")) return;

  root.style.setProperty("--reveal-x", `${x}px`);
  root.style.setProperty("--reveal-y", `${y}px`);
  root.style.setProperty("--reveal-feather", `${FEATHER_PX}px`);
  root.style.setProperty("--reveal-end", `${Math.ceil(endRadius)}px`);
  root.classList.add("theme-reveal");

  try {
    const transition = document.startViewTransition(() => {
      flushSync(() => {
        applyTheme();
      });
    });

    const cleanup = () => root.classList.remove("theme-reveal");
    void transition.finished.then(cleanup, cleanup);
  } catch {
    root.classList.remove("theme-reveal");
    applyTheme();
  }
}
