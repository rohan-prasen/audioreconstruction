"use client";

import * as React from "react";
import { BookOpen } from "lucide-react";

import { cn } from "@workspace/ui/lib/utils";

export interface DocsConstructionButtonProps {
  /**
   * "header" renders just the Docs button wrapped in the yellow-black
   * construction sticker (with a hover/focus "Docs - coming soon" popover).
   * "footer" adds the top-right superscript "coming soon" exponent tag
   * and matches the footer's compact bordered control height.
   */
  variant?: "header" | "footer";
  /**
   * Controls when the construction tape wrap-in animation plays.
   */
  wrapped?: boolean;
  className?: string;
  /** Fired on click / Enter / Space (Docs stays "coming soon" — use for a toast). */
  onActivate?: () => void;
}

/**
 * Un-clickable, highlightable "Docs" button wrapped in a yellow-black
 * construction hazard sticker that animates onto the button on load.
 */
export function DocsConstructionButton({
  variant = "header",
  wrapped = true,
  className,
  onActivate,
}: DocsConstructionButtonProps) {
  const isFooter = variant === "footer";

  return (
    <span
      role="button"
      tabIndex={0}
      aria-disabled="true"
      aria-label="Docs, coming soon"
      onClick={(event) => {
        event.preventDefault();
        onActivate?.();
      }}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onActivate?.();
        }
      }}
      className={cn(
        "group relative inline-flex select-none items-center justify-center rounded-md cursor-not-allowed outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background pointer-coarse:after:absolute pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:inset-x-0 pointer-coarse:after:content-['']",
        className,
      )}
    >
      {/* Yellow-black diagonal construction tape wrapper (unrolls on load) */}
      <span
        data-wrapped={wrapped ? "true" : "false"}
        aria-hidden="true"
        className="docs-tape-wrap pointer-events-none absolute -inset-[2px] rounded-[7px] shadow-[0_2px_8px_rgba(0,0,0,0.3)] group-hover:scale-[1.03] group-hover:brightness-110 group-focus-visible:scale-[1.03] group-focus-visible:brightness-110 motion-reduce:group-hover:scale-100"
      />

      {/* Inner matte surface keeping "Docs" crisp and highlightable */}
      <span
        className={cn(
          "relative z-10 inline-flex items-center gap-1.5 rounded-[5px] bg-background/95 font-medium text-foreground/85 transition-colors duration-200 group-hover:bg-background group-hover:text-foreground group-focus-visible:bg-background group-focus-visible:text-foreground",
          isFooter ? "h-8 px-2.5 text-xs" : "h-7 px-2.5 text-[13px]",
        )}
      >
        {isFooter && (
          <BookOpen
            className="size-3.5 text-muted-foreground transition-transform duration-200 ease-out group-hover:-rotate-6 group-hover:text-[#f5b700] motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
        )}
        <span>Docs</span>
      </span>

      {/* Header variant: subtle hover/focus popover so visitors know why Docs is disabled */}
      {!isFooter && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute top-full left-1/2 z-50 mt-2.5 -translate-x-1/2 translate-y-1 whitespace-nowrap rounded-md border border-border bg-popover px-2.5 py-1 text-xs font-medium text-popover-foreground opacity-0 shadow-md transition-all duration-200 ease-out group-hover:translate-y-0 group-hover:opacity-100 group-focus-visible:translate-y-0 group-focus-visible:opacity-100 motion-reduce:transition-none"
        >
          Docs &middot; coming soon
        </span>
      )}

      {/* Footer variant: top-right superscript "coming soon" exponent tag */}
      {isFooter && (
        <sup
          data-wrapped={wrapped ? "true" : "false"}
          className="docs-coming-soon pointer-events-none absolute -top-2.5 -right-2 z-20 whitespace-nowrap rounded-full border border-[#141416] bg-[#f5b700] px-1.5 py-[1px] font-mono text-[9.5px] leading-tight font-bold tracking-tight text-[#141416] lowercase shadow-xs transition-transform duration-200 ease-out group-hover:-translate-y-0.5 group-hover:scale-105 motion-reduce:transition-none"
        >
          coming soon
        </sup>
      )}
    </span>
  );
}
