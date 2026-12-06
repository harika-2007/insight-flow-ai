import type { ButtonHTMLAttributes } from "react";

import { cn } from "../../lib/cn";

type Variant = "primary" | "secondary" | "ghost";

const variants: Record<Variant, string> = {
  primary:
    "bg-bronze-600 text-ivory-50 hover:bg-bronze-500 border border-bronze-600 shadow-sm",
  secondary:
    "bg-surface text-ink-700 border border-taupe-300 hover:border-taupe-400 hover:bg-ivory-100",
  ghost: "text-taupe-600 hover:bg-beige-100 border border-transparent",
};

export function Button({
  variant = "secondary",
  className,
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type={type}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        variants[variant],
        className,
      )}
      {...props}
    />
  );
}
