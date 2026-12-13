import { SignIn } from "@clerk/react";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";
import { DitherBackground } from "@workspace/ui/components/gooseui-dither-background";
import { MotionReveal } from "@workspace/ui/components/workspace-motion";

export default function SignInPage() {
  return (
    <WorkspaceShell>
      <DitherBackground className="fixed inset-0 -z-10" pixelSize={3} />
      <MotionReveal
        y={10}
        className="audio-auth-text flex min-h-[60vh] flex-col items-center justify-center gap-6"
      >
        <SignIn path="/sign-in" withSignUp />
      </MotionReveal>
    </WorkspaceShell>
  );
}
