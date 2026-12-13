import { SignIn } from "@clerk/react";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";
import { MotionReveal } from "@workspace/ui/components/workspace-motion";
import { Music2 } from "lucide-react";

export default function SignInPage() {
  return (
    <WorkspaceShell>
      <MotionReveal
        y={10}
        className="audio-auth-text flex min-h-[60vh] flex-col items-center justify-center gap-6"
      >
        <div className="grid size-10 place-items-center rounded-lg border bg-card">
          <Music2 aria-hidden="true" className="size-5" />
        </div>
        <SignIn path="/sign-in" withSignUp />
      </MotionReveal>
    </WorkspaceShell>
  );
}
