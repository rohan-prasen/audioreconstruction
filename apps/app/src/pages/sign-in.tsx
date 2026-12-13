import { SignIn } from "@clerk/react";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";

export default function SignInPage() {
  return (
    <WorkspaceShell>
      <div className="flex justify-center">
        <SignIn path="/sign-in" withSignUp />
      </div>
    </WorkspaceShell>
  );
}
