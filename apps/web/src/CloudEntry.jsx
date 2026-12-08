import "@workspace/ui/globals.css";

import { ClerkProvider } from "@clerk/react";
import CloudReconstruction from "./CloudReconstruction.jsx";

export default function CloudEntry() {
  const key = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;
  if (!key) return <main role="alert">Clerk is not configured for this deployment.</main>;
  return (
    <ClerkProvider publishableKey={key}>
      <CloudReconstruction />
    </ClerkProvider>
  );
}
