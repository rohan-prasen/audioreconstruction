import { cn } from "@workspace/ui/lib/utils"

export interface BrandMarkProps {
  className?: string
  "aria-label"?: string
}

/**
 * Extracted geometric emblem (discrete digital blocks weaving into continuous
 * analog waveforms) from the repository brand logo, with text omitted.
 * Uses CSS mask-image so the emblem inherits `currentColor` cleanly in any theme.
 */
export function BrandMark({ className, ...props }: BrandMarkProps) {
  return (
    <span
      role={props["aria-label"] ? "img" : undefined}
      aria-hidden={props["aria-label"] ? undefined : true}
      aria-label={props["aria-label"]}
      className={cn(
        "inline-block aspect-[804/369] bg-current select-none",
        className,
      )}
      style={{
        maskImage: 'url("/assets/brand/logo-emblem-mask.png")',
        WebkitMaskImage: 'url("/assets/brand/logo-emblem-mask.png")',
        maskSize: "contain",
        WebkitMaskSize: "contain",
        maskRepeat: "no-repeat",
        WebkitMaskRepeat: "no-repeat",
        maskPosition: "center",
        WebkitMaskPosition: "center",
      }}
    />
  )
}
