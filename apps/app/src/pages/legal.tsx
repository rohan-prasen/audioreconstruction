import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";
import { Button } from "@workspace/ui/components/button";
import {
  LegalDocument,
  PRIVACY_DOC,
  TERMS_DOC,
  type LegalDoc,
} from "@workspace/ui/components/legal-page";
import { triggerThemeReveal } from "@workspace/ui/lib/theme-transition";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useEffect } from "react";
import { Link } from "react-router";

function LegalRoute({ doc }: { doc: LegalDoc }) {
  const { resolvedTheme, setTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  useEffect(() => {
    const title = document.title;
    document.title = `${doc.title} | audioreconstruction`;
    return () => {
      document.title = title;
    };
  }, [doc.title]);

  const actions = (
    <Button
      size="icon-sm"
      variant="ghost"
      className="rounded-md transition-colors"
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      onClick={(event) => {
        const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
        triggerThemeReveal(() => setTheme(isDark ? "light" : "dark"), {
          x: left + width / 2,
          y: top + height / 2,
        });
      }}
    >
      {isDark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
    </Button>
  );

  return (
    <WorkspaceShell actions={actions}>
      <LegalDocument
        doc={doc}
        variant="app"
        backHref="/"
        backLabel="Back to workspace"
        renderLink={({ href, className, children }) => (
          <Link to={href} className={className}>
            {children}
          </Link>
        )}
      />
    </WorkspaceShell>
  );
}

export function PrivacyPage() {
  return <LegalRoute doc={PRIVACY_DOC} />;
}

export function TermsOfServicePage() {
  return <LegalRoute doc={TERMS_DOC} />;
}
