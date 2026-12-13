import { SignUp } from "@clerk/react";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";

export default function SignUpPage() {
  return (
    <WorkspaceShell>
      <div className="flex justify-center">
        <SignUp path="/sign-up" />
      </div>
    </WorkspaceShell>
  );
}
