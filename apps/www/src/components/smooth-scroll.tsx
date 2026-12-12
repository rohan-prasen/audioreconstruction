"use client"

import * as React from "react"
import { ReactLenis } from "lenis/react"

export function SmoothScroll() {
  // Anchor nav (#story, #try, ...) sets location.hash for the smooth-scroll jump,
  // but we don't want that hash surviving into a later reload's address bar.
  React.useEffect(() => {
    const stripHash = () => {
      if (window.location.hash) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search)
      }
    }
    stripHash()
    window.addEventListener("hashchange", stripHash)
    return () => window.removeEventListener("hashchange", stripHash)
  }, [])

  return (
    <ReactLenis
      root
      options={{
        lerp: 0.12,
        smoothWheel: true,
        anchors: true,
        stopInertiaOnNavigate: true,
        allowNestedScroll: true,
        respectReducedMotion: true,
      }}
    />
  )
}
