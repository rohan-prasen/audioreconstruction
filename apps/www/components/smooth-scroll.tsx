"use client"

import { ReactLenis } from "lenis/react"

export function SmoothScroll() {
  return (
    <ReactLenis
      root
      options={{
        lerp: 0.12,
        smoothWheel: true,
        anchors: { offset: -80 },
        stopInertiaOnNavigate: true,
        allowNestedScroll: true,
        respectReducedMotion: true,
      }}
    />
  )
}
