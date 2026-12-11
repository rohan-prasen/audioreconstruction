import { UserButton, useClerk, useUser } from "@clerk/react"
import { useLocation } from "react-router"
import { useState, useSyncExternalStore } from "react"

const subscribe = () => () => {}

export function AuthEntry({ children }: { children: React.ReactNode }) {
  const { isLoaded, isSignedIn } = useUser()
  const { openSignIn } = useClerk()
  const { pathname } = useLocation()
  const [guest, setGuest] = useState(
    () =>
      typeof window !== "undefined" &&
      localStorage.getItem("audioreconstruction-guest") === "true",
  )
  const ready = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  )

  if (pathname.startsWith("/sign-in") || pathname.startsWith("/sign-up"))
    return children

  if (!ready || !isLoaded) return null

  return (
    <>
      {isSignedIn ? (
        <UserButton />
      ) : (
        <div>
          <button onClick={() => openSignIn({ withSignUp: true })}>
            Sign in or sign up
          </button>
          {!guest && (
            <button
              onClick={() => {
                localStorage.setItem("audioreconstruction-guest", "true")
                setGuest(true)
              }}
            >
              Continue as guest
            </button>
          )}
        </div>
      )}
      {(isSignedIn || guest) && children}
    </>
  )
}
