"use client";

import * as React from "react";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";

import { triggerThemeReveal } from "@workspace/ui/lib/theme-transition";

const emptySubscribe = () => () => {};

function useIsMounted() {
  return React.useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
}

export function ThemeToggle({
  variant = "pill",
  anchor,
}: {
  variant?: "icon" | "pill";
  anchor?: "header" | "footer";
}) {
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useIsMounted();
  const isDark = !mounted || resolvedTheme === "dark";

  const handleToggle = (event: React.MouseEvent<HTMLButtonElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const origin = {
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    };
    const next = isDark ? "light" : "dark";
    triggerThemeReveal(() => setTheme(next), origin);
  };

  if (variant === "icon") {
    return (
      <button
        type="button"
        data-theme-toggle-anchor={anchor}
        onClick={handleToggle}
        aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
        className="group relative inline-flex size-8 items-center justify-center rounded-md border border-border bg-secondary/65 text-muted-foreground transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:-inset-1 pointer-coarse:after:content-['']"
      >
        {isDark ? (
          <Sun
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:rotate-45 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
        ) : (
          <Moon
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:-rotate-12 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
        )}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute top-full left-1/2 z-50 mt-2 -translate-x-1/2 translate-y-1 rounded-md border border-border bg-popover px-2.5 py-1 text-xs font-medium whitespace-nowrap text-popover-foreground opacity-0 shadow-md transition duration-200 ease-out group-hover:translate-y-0 group-hover:opacity-100 group-focus-visible:translate-y-0 group-focus-visible:opacity-100 motion-reduce:transition-none"
        >
          {isDark ? "Light theme" : "Dark theme"}
        </span>
      </button>
    );
  }

  return (
    <button
      type="button"
      data-theme-toggle-anchor={anchor}
      onClick={handleToggle}
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      title={isDark ? "Switch to light theme" : "Switch to dark theme"}
      className="group inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-secondary/70 px-2.5 text-xs font-medium text-muted-foreground transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none"
    >
      {isDark ? (
        <>
          <Sun
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:rotate-45 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
          <span>Light</span>
        </>
      ) : (
        <>
          <Moon
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:-rotate-12 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
          <span>Dark</span>
        </>
      )}
    </button>
  );
}
