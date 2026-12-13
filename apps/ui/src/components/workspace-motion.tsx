import { AnimatePresence, MotionConfig, motion, useReducedMotion } from "motion/react";
import type { ReactNode } from "react";

export const WORKSPACE_EASE = [0.23, 1, 0.32, 1] as const;

export function WorkspaceMotionRoot({ children }: { children: ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>;
}

export function MotionReveal({
  children,
  className,
  delay = 0,
  y = 8,
}: {
  children: ReactNode;
  className?: string;
  delay?: number;
  y?: number;
}) {
  const reduce = useReducedMotion();

  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: reduce ? 0 : y }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: reduce ? 0 : -4 }}
      transition={{
        duration: reduce ? 0.14 : 0.22,
        delay: reduce ? 0 : delay,
        ease: WORKSPACE_EASE,
      }}
    >
      {children}
    </motion.div>
  );
}

export function MotionSwap({
  stageKey,
  children,
  className,
  y = 6,
}: {
  stageKey: string;
  children: ReactNode;
  className?: string;
  y?: number;
}) {
  const reduce = useReducedMotion();

  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={stageKey}
        className={className}
        initial={{ opacity: 0, y: reduce ? 0 : y }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: reduce ? 0 : -4 }}
        transition={{
          duration: reduce ? 0.12 : 0.18,
          ease: WORKSPACE_EASE,
        }}
      >
        {children}
      </motion.div>
    </AnimatePresence>
  );
}

export function MotionAlert({
  show,
  alertKey,
  children,
}: {
  show: boolean;
  alertKey: string;
  children: ReactNode;
}) {
  const reduce = useReducedMotion();

  return (
    <AnimatePresence initial={false}>
      {show && (
        <motion.div
          key={alertKey}
          initial={{ opacity: 0, y: reduce ? 0 : -4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: reduce ? 0 : -4 }}
          transition={{ duration: reduce ? 0.12 : 0.18, ease: WORKSPACE_EASE }}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function MotionPresenceList({
  children,
  className,
  label,
}: {
  children: ReactNode;
  className?: string;
  label: string;
}) {
  return (
    <ul aria-label={label} className={className}>
      <AnimatePresence initial={false}>{children}</AnimatePresence>
    </ul>
  );
}
