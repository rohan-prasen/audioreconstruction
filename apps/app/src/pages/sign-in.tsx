import { SignIn } from "@clerk/react"

export default function SignInPage() {
  return <SignIn path="/sign-in" withSignUp />
}
