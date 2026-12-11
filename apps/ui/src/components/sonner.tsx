"use client";

import { Toaster as SonnerToaster } from "sonner";

// Project-styled Sonner Toaster: bottom-right, always closeable with an X,
// painted with the design-system popover tokens so it matches both themes.
// Pass `theme` from the app's theme provider.
export function Toaster(props: React.ComponentProps<typeof SonnerToaster>) {
  return (
    <SonnerToaster
      position="bottom-right"
      closeButton
      toastOptions={{
        style: {
          background: "var(--popover)",
          color: "var(--popover-foreground)",
          border: "1px solid var(--border)",
        },
      }}
      {...props}
    />
  );
}
