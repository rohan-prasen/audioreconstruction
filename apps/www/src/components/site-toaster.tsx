"use client"

import { useTheme } from "next-themes"

import { Toaster } from "@workspace/ui/components/sonner"

// Mounts the shared Sonner Toaster and keeps it in sync with the next-themes
// theme so toasts render in the active light/dark palette.
export function SiteToaster() {
  const { resolvedTheme } = useTheme()
  return <Toaster theme={resolvedTheme === "light" ? "light" : "dark"} />
}
