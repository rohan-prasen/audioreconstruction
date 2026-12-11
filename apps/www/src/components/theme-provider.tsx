"use client"

import * as React from "react"
import { ThemeProvider as NextThemesProvider, useTheme } from "next-themes"

import { triggerThemeReveal } from "@workspace/ui/lib/theme-transition"

function ThemeKeyboardShortcut() {
  const { resolvedTheme, setTheme } = useTheme()

  React.useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key.toLowerCase() !== "d") return
      if (
        event.altKey ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey ||
        event.defaultPrevented
      )
        return
      if (
        event.target instanceof Element &&
        event.target.closest(
          "button, a, input, textarea, select, [contenteditable=true]"
        )
      )
        return
      triggerThemeReveal(() =>
        setTheme(resolvedTheme === "dark" ? "light" : "dark")
      )
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [resolvedTheme, setTheme])

  return null
}

function ThemeProvider({
  children,
  ...props
}: React.ComponentProps<typeof NextThemesProvider>) {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="dark"
      enableSystem={false}
      disableTransitionOnChange
      {...props}
    >
      <ThemeKeyboardShortcut />
      {children}
    </NextThemesProvider>
  )
}

export { ThemeProvider }
