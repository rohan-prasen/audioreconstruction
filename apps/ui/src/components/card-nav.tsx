"use client";

import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUpRight } from "lucide-react";

import { useReducedMotion } from "@workspace/ui/hooks/use-reduced-motion";
import { cn } from "@workspace/ui/lib/utils";

export interface CardNavItem {
  label: string;
  href?: string;
  description?: string;
  /** Called on select (after the menu closes). Use for non-navigating items. */
  onSelect?: () => void;
  /** Render muted + skip navigation (e.g. a "coming soon" entry). */
  muted?: boolean;
}

// React Bits-style CardNav, ported token-native: a hamburger that expands a
// panel of stacked nav cards with a staggered rise. Built for the mobile
// header (the desktop nav stays inline). Closes on outside pointer-down,
// Escape, and selection; honours prefers-reduced-motion.
export function CardNav({ items, className }: { items: CardNavItem[]; className?: string }) {
  const [open, setOpen] = React.useState(false);
  const reduceMotion = useReducedMotion();
  const panelId = React.useId();

  React.useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const onDown = (e: PointerEvent) => {
      const el = e.target as Element | null;
      if (el?.closest(`[data-card-nav="${panelId}"]`)) return;
      setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
    };
  }, [open, panelId]);

  const select = (item: CardNavItem) => {
    setOpen(false);
    item.onSelect?.();
  };

  const duration = reduceMotion ? 0 : 0.22;

  return (
    <div data-card-nav={panelId} className={cn("relative", className)}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={open ? "Close menu" : "Open menu"}
        onClick={() => setOpen((v) => !v)}
        className="group relative inline-flex size-8 items-center justify-center rounded-md border border-border bg-secondary/65 text-foreground transition-colors hover:bg-secondary"
      >
        <span className="relative block h-3 w-4">
          <span
            className={cn(
              "absolute left-0 h-[1.5px] w-full rounded-full bg-current transition-all duration-200 ease-out",
              open ? "top-1/2 -translate-y-1/2 rotate-45" : "top-0.5",
            )}
          />
          <span
            className={cn(
              "absolute left-0 h-[1.5px] w-full rounded-full bg-current transition-all duration-200 ease-out",
              open ? "top-1/2 -translate-y-1/2 -rotate-45" : "bottom-0.5",
            )}
          />
        </span>
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            id={panelId}
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration }}
            className="absolute top-[calc(100%+0.5rem)] right-0 z-50 w-[min(20rem,calc(100vw-1.5rem))] space-y-2 rounded-xl border border-border bg-popover/60 p-2 shadow-raised backdrop-blur-xl backdrop-saturate-150"
          >
            {items.map((item, idx) => {
              const content = (
                <>
                  <span className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-foreground">{item.label}</span>
                    <ArrowUpRight
                      className="size-4 text-muted-foreground transition-transform duration-200 ease-out group-hover/card:translate-x-0.5 group-hover/card:-translate-y-0.5 group-hover/card:text-signal"
                      aria-hidden="true"
                    />
                  </span>
                  {item.description ? (
                    <span className="mt-0.5 block text-xs text-muted-foreground">
                      {item.description}
                    </span>
                  ) : null}
                </>
              );

              const cardClass = cn(
                "group/card block rounded-lg border border-border bg-card/55 px-3.5 py-3 text-left transition-colors hover:bg-accent/60",
                item.muted && "opacity-90",
              );

              return (
                <motion.div
                  key={item.label}
                  initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration, delay: reduceMotion ? 0 : idx * 0.04 }}
                >
                  {item.href && !item.muted ? (
                    <a href={item.href} className={cardClass} onClick={() => select(item)}>
                      {content}
                    </a>
                  ) : (
                    <button
                      type="button"
                      className={cn(cardClass, "w-full")}
                      onClick={() => select(item)}
                    >
                      {content}
                    </button>
                  )}
                </motion.div>
              );
            })}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
