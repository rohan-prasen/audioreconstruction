import type { Metadata } from "next"
import { Geist, Geist_Mono } from "next/font/google"

import { SiteToaster } from "@/components/site-toaster"
import { SmoothScroll } from "@/components/smooth-scroll"
import { ThemeProvider } from "@/components/theme-provider"
import { cn } from "@/lib/utils"
import "lenis/dist/lenis.css"
import "./globals.css"

const geistSans = Geist({
  subsets: ["latin"],
  variable: "--font-geist-sans",
})

const geistMono = Geist_Mono({
  subsets: ["latin"],
  variable: "--font-geist-mono",
})

export const metadata: Metadata = {
  icons: {
    icon: { url: "/assets/brand/dark-design.svg", type: "image/svg+xml" },
  },
  title: "audioreconstruction: Carry the MP3. Make the FLAC when you need it.",
  description:
    "Our audio super-resolution model estimates detail lost during MP3 compression and gives you a reconstructed 44.1 kHz / 16-bit FLAC to keep, in the browser or locally via CLI.",
  openGraph: {
    title:
      "audioreconstruction: Carry the MP3. Make the FLAC when you need it.",
    description:
      "Estimate high-frequency detail lost during MP3 compression and keep the reconstructed FLAC for any player or listening setup.",
    type: "website",
  },
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={cn(geistSans.variable, geistMono.variable)}
    >
      <body>
        <ThemeProvider>
          <SmoothScroll />
          {children}
          <SiteToaster />
        </ThemeProvider>
      </body>
    </html>
  )
}
