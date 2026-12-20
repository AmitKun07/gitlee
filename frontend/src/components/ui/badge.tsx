import type { ReactNode } from "react";

export type BadgeTone = "neutral" | "violet" | "cyan" | "green" | "red";

const TONE_CLASS: Record<BadgeTone, string> = {
  neutral: "badge",
  violet: "badge badge-violet",
  cyan: "badge badge-cyan",
  green: "badge badge-green",
  red: "badge badge-red",
};

export function Badge({
  tone = "neutral",
  className = "",
  children,
}: {
  tone?: BadgeTone;
  className?: string;
  children: ReactNode;
}) {
  return <span className={`${TONE_CLASS[tone]} ${className}`.trim()}>{children}</span>;
}
