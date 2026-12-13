"use client";

import * as React from "react";
import { ReactLenis, type LenisRef } from "lenis/react";

export function SmoothScroll() {
  const lenisRef = React.useRef<LenisRef>(null);

  // Anchor nav (#story, #try, ...) sets location.hash for the smooth-scroll jump,
  // but we don't want that hash surviving into a later reload's address bar.
  React.useEffect(() => {
    const stripHash = () => {
      if (window.location.hash) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
    };
    stripHash();
    window.addEventListener("hashchange", stripHash);
    return () => window.removeEventListener("hashchange", stripHash);
  }, []);

  // Astro's <ClientRouter /> intercepts same-page hash links (preventDefault +
  // its own navigation with scroll restoration), which fights Lenis and leaves
  // the page where it was. Claim those clicks in the capture phase so the
  // router (which bails on defaultPrevented events) never handles them.
  React.useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const target = event.target as Element | null;
      const anchor = target?.closest?.('a[href^="#"]');
      const hash = anchor?.getAttribute("href");
      if (!hash || hash === "#") return;
      event.preventDefault();
      lenisRef.current?.lenis?.scrollTo(hash === "#top" ? 0 : hash);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  return (
    <ReactLenis
      root
      ref={lenisRef}
      options={{
        lerp: 0.12,
        smoothWheel: true,
        stopInertiaOnNavigate: true,
        allowNestedScroll: true,
        respectReducedMotion: true,
      }}
    />
  );
}
