import { ThemeProvider } from "./theme-provider"
import { SmoothScroll } from "./smooth-scroll"
import { SiteToaster } from "./site-toaster"
import LandingPage from "./landing-page"

export function SiteApp() {
  return (
    <ThemeProvider>
      <SmoothScroll />
      <LandingPage />
      <SiteToaster />
    </ThemeProvider>
  )
}
