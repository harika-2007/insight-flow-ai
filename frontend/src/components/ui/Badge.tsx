import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

type Tone = "neutral" | "bronze" | "sage" | "terracotta";

const toneClasses: Record<Tone, string> = {
  neutral: "border-beige-300 bg-beige-100 text-taupe-600",
  bronze: "border-bronze-200 bg-bronze-100 text-bronze-600",
  sage: "border-sage-500/25 bg-sage-100 text-sage-500",
  terracotta: "border-terracotta-500/25 bg-terracotta-100 text-terracotta-500",
};

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium",
        toneClasses[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function StatusDot({ tone }: { tone: Tone }) {
  const dotClasses: Record<Tone, string> = {
    neutral: "bg-taupe-400",
    bronze: "bg-bronze-500",
    sage: "bg-sage-500",
    terracotta: "bg-terracotta-500",
  };
  return <span className={cn("size-2 rounded-full", dotClasses[tone])} aria-hidden="true" />;
}
