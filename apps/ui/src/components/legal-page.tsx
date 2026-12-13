import { ArrowLeft, Check, Link2 } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Button } from "./button";
import { MotionReveal, WorkspaceMotionRoot } from "./workspace-motion";

export interface LegalSection {
  id: string;
  heading: string;
  paragraphs: string[];
  items?: string[];
}

export interface LegalDoc {
  slug: "/privacy" | "/terms-of-service";
  siblingSlug: "/privacy" | "/terms-of-service";
  siblingLabel: string;
  title: string;
  summary: string;
  updated: string;
  sections: LegalSection[];
}

export const PRIVACY_DOC: LegalDoc = {
  slug: "/privacy",
  siblingSlug: "/terms-of-service",
  siblingLabel: "Terms of service",
  title: "Privacy policy",
  summary:
    "How audioreconstruction collects, uses, and deletes account details, browser storage, and uploaded audio files.",
  updated: "2026-12-13",
  sections: [
    {
      id: "data-we-collect",
      heading: "Information we collect",
      paragraphs: [
        "We collect only the minimum information required to authenticate your session, enforce fair usage allowances, and process your audio files.",
      ],
      items: [
        "Account information: when you sign in with Google, GitHub, or email through Clerk, we receive your email address, email verification status, and basic account identifier.",
        "Guest session data: when you use guest mode without signing in, we issue a signed guest token and track rolling 24-hour audio-minute allowances by guest token and network IP address.",
        "Audio files: the MP3 files you choose to upload for reconstruction and the temporary 44.1 kHz stereo FLAC files generated from them.",
        "Operational logs: minimal request metadata (timestamps, status codes, and error codes) used to keep the service reliable and prevent abuse.",
      ],
    },
    {
      id: "how-we-use-data",
      heading: "How we use your information",
      paragraphs: ["We use your information exclusively to operate audioreconstruction:"],
      items: [
        "Authenticate your account and maintain your session across visits.",
        "Enforce rolling 24-hour audio-minute allowances (10 audio minutes / 24hrs for guests; 100 audio minutes / 24hrs for signed-in accounts, plus shared network limits).",
        "Upload your MP3s, run audio super-resolution inference, and generate time-limited FLAC download links.",
        "Detect abuse, enforce rate limits, and diagnose service errors.",
      ],
    },
    {
      id: "google-user-data",
      heading: "Google sign-in and user data",
      paragraphs: [
        "When you sign in with Google, audioreconstruction requests only standard authentication scopes (openid, email, and basic profile) via Clerk. We use your Google email address solely to identify your account and maintain your personal audio allowance.",
        "We do not sell your Google user data, use it for advertising, or share it with third parties except the infrastructure providers required to operate the service.",
      ],
    },
    {
      id: "audio-retention",
      heading: "Audio file handling and deletion",
      paragraphs: [
        "Audio files are transferred directly between your browser and temporary cloud storage using short-lived, single-file signed URLs.",
        "Source MP3 uploads are deleted automatically once reconstruction finishes or fails. Reconstructed FLAC outputs remain available only until their batch expiry window elapses, after which they are automatically purged. We never use your uploaded audio or reconstructed outputs to train machine learning models.",
      ],
    },
    {
      id: "browser-storage",
      heading: "Browser storage",
      paragraphs: [
        "We store small functional keys in your browser's localStorage to remember your active batch reference, guest token, theme preference, and sign-in state so returning in the same browser restores your workspace. We do not use third-party advertising cookies.",
      ],
    },
    {
      id: "service-providers",
      heading: "Infrastructure and processors",
      paragraphs: [
        "audioreconstruction relies on trusted third-party infrastructure providers to deliver the service:",
      ],
      items: [
        "Clerk — user authentication and session management.",
        "Google Cloud — API hosting, job queueing, quota storage, and GPU audio inference.",
        "Microsoft Azure Blob Storage — temporary encrypted storage for MP3 uploads and FLAC downloads.",
        "Vercel — web application hosting and static asset delivery.",
      ],
    },
    {
      id: "your-choices",
      heading: "Your choices and contact",
      paragraphs: [
        "You can sign out at any time from the account menu, clear local browser storage to remove saved session references, or run the open-source audioreconstructor CLI locally without sending audio to our servers.",
        "For privacy questions or account deletion requests, contact the maintainer at @RohanPrasen or open a request via the audioreconstruction GitHub repository.",
      ],
    },
  ],
};

export const TERMS_DOC: LegalDoc = {
  slug: "/terms-of-service",
  siblingSlug: "/privacy",
  siblingLabel: "Privacy policy",
  title: "Terms of service",
  summary:
    "The rules for using the hosted audioreconstruction web app, API, and audio reconstruction service.",
  updated: "2026-12-13",
  sections: [
    {
      id: "service-overview",
      heading: "Using audioreconstruction",
      paragraphs: [
        "audioreconstruction provides an audio super-resolution tool that reconstructs lossy MP3 files into 44.1 kHz / 16-bit stereo FLAC files. By using the hosted web app or API, you agree to these terms and our Privacy policy.",
      ],
    },
    {
      id: "your-content",
      heading: "Your audio and rights",
      paragraphs: [
        "You retain full ownership and rights to any audio files you upload and any reconstructed FLAC files you download. You are responsible for ensuring you have the right to upload and process the audio files you submit.",
        "You grant us a temporary, limited license solely to transfer, process, and deliver your reconstructed files during the active job and download window.",
      ],
    },
    {
      id: "allowances-and-fair-use",
      heading: "Allowances and fair use",
      paragraphs: [
        "Hosted reconstruction is provided with rolling 24-hour audio-minute allowances (10 audio minutes / 24hrs for guests and 100 audio minutes / 24hrs for verified signed-in accounts, subject to shared network caps) as well as per-track size and duration limits.",
      ],
      items: [
        "Do not attempt to bypass quotas, rate limits, or authentication controls.",
        "Do not automate bulk scraping or submit malformed or malicious files to disrupt the service.",
        "For unlimited offline processing, use the open-source audioreconstructor CLI on your own hardware.",
      ],
    },
    {
      id: "output-availability",
      heading: "Temporary outputs and availability",
      paragraphs: [
        "Reconstructed FLAC files are stored temporarily and expire automatically after their download window. Download any files you want to keep before they expire; we do not provide permanent audio storage.",
        "The service is provided on an as-is and as-available basis. Because neural audio reconstruction estimates missing high-frequency detail, output quality may vary by source recording.",
      ],
    },
    {
      id: "changes-and-suspension",
      heading: "Changes and suspension",
      paragraphs: [
        "We may adjust quotas, file limits, or these terms as the service evolves. We reserve the right to suspend or restrict access if an account or network abuses the service or violates these terms.",
      ],
    },
    {
      id: "contact",
      heading: "Contact",
      paragraphs: [
        "Questions about these terms can be directed to @RohanPrasen or raised through the audioreconstruction GitHub repository.",
      ],
    },
  ],
};

export function LegalDocument({
  doc,
  variant = "app",
  backHref = "/",
  backLabel = "Back to workspace",
  renderLink,
}: {
  doc: LegalDoc;
  variant?: "app" | "www";
  backHref?: string;
  backLabel?: string;
  renderLink?: (props: { href: string; className: string; children: ReactNode }) => ReactNode;
}) {
  const [copied, setCopied] = useState(false);
  const copyTimer = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
    },
    [],
  );

  const link = (href: string, className: string, children: ReactNode) =>
    renderLink ? (
      renderLink({ href, className, children })
    ) : (
      <a href={href} className={className}>
        {children}
      </a>
    );

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      toast("Link copied to clipboard");
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopied(false), 1800);
    } catch {
      toast("Could not copy link");
    }
  };

  return (
    <WorkspaceMotionRoot>
      <article
        className={
          variant === "app"
            ? "audio-workspace-content mx-auto max-w-[66ch]"
            : "mx-auto max-w-[66ch]"
        }
      >
        <MotionReveal delay={0} y={8}>
          {link(
            backHref,
            "inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground",
            <>
              <ArrowLeft className="size-3.5" aria-hidden="true" />
              <span>{backLabel}</span>
            </>,
          )}

          <h1
            className={
              variant === "www"
                ? "mt-6 font-display text-[clamp(2rem,5vw,3rem)] leading-[1.08] font-bold tracking-[-0.03em] text-balance text-foreground"
                : "mt-6 text-3xl leading-[1.1] font-bold tracking-[-0.035em] text-balance text-foreground sm:text-[2.25rem]"
            }
          >
            {doc.title}
          </h1>

          <p className="mt-3 text-[15px] leading-relaxed text-pretty text-muted-foreground">
            {doc.summary}
          </p>
        </MotionReveal>

        <MotionReveal delay={0.04} y={6}>
          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-y border-border py-3 text-xs text-muted-foreground">
            <span className="font-mono tabular-nums">Updated {doc.updated}</span>
            <div className="flex items-center gap-2">
              {link(
                doc.siblingSlug,
                "rounded-md px-2 py-1 font-medium text-foreground/85 transition-colors hover:bg-secondary hover:text-foreground",
                doc.siblingLabel,
              )}
              <Button
                type="button"
                variant="ghost"
                size="xs"
                className="rounded-md transition-colors"
                onClick={() => void copyLink()}
              >
                {copied ? (
                  <Check
                    className="size-3.5 text-[var(--audio-signal,var(--signal))]"
                    aria-hidden="true"
                  />
                ) : (
                  <Link2 className="size-3.5" aria-hidden="true" />
                )}
                <span>{copied ? "Copied" : "Copy link"}</span>
              </Button>
            </div>
          </div>
        </MotionReveal>

        <MotionReveal delay={0.08} y={8}>
          <div className="mt-8 space-y-8">
            {doc.sections.map((section, index) => (
              <section
                key={section.id}
                aria-labelledby={section.id}
                className={index === 0 ? undefined : "border-t border-border/70 pt-7"}
              >
                <h2
                  id={section.id}
                  className="text-base font-semibold tracking-[-0.015em] text-foreground"
                >
                  {section.heading}
                </h2>
                <div className="mt-3 space-y-3 text-[15px] leading-[1.68] text-muted-foreground">
                  {section.paragraphs.map((paragraph, pIndex) => (
                    <p key={pIndex} className="text-pretty">
                      {paragraph}
                    </p>
                  ))}
                  {section.items && (
                    <ul className="list-disc space-y-2 pl-5 marker:text-muted-foreground/60">
                      {section.items.map((item, iIndex) => (
                        <li key={iIndex} className="text-pretty">
                          {item}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </section>
            ))}
          </div>
        </MotionReveal>
      </article>
    </WorkspaceMotionRoot>
  );
}
