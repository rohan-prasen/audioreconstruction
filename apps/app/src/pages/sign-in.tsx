import { SignIn } from "@clerk/react";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";
import { MotionReveal } from "@workspace/ui/components/workspace-motion";

export default function SignInPage() {
  return (
    <WorkspaceShell>
      <MotionReveal y={10} className="audio-auth-text flex justify-center">
        <SignIn path="/sign-in" withSignUp />
      </MotionReveal>
    </WorkspaceShell>
  );
}
