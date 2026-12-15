import { SignUp } from "@clerk/react";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";
import { MotionReveal } from "@workspace/ui/components/workspace-motion";

export default function SignUpPage() {
  return (
    <WorkspaceShell>
      <MotionReveal
        y={10}
        className="audio-auth-text flex min-h-[60vh] flex-col items-center justify-center gap-6"
      >
        <SignUp path="/sign-up" />
      </MotionReveal>
    </WorkspaceShell>
  );
}
