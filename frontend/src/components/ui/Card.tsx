import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

interface CardProps {
  children: ReactNode;
  className?: string;
  as?: "section" | "article" | "div";
}

export function Card({ children, className, as: Tag = "section" }: CardProps) {
  return (
    <Tag
      className={cn(
        "rounded-[var(--radius-card)] border border-beige-200 bg-surface shadow-[var(--shadow-panel)]",
        className,
      )}
    >
      {children}
    </Tag>
  );
}

export function CardHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-beige-200/80 px-5 py-4">
      <div>
        <h2 className="text-sm font-semibold tracking-tight text-ink-900">{title}</h2>
        {description ? (
          <p className="mt-1 text-xs leading-relaxed text-taupe-500">{description}</p>
        ) : null}
      </div>
      {action}
    </div>
  );
}

export function CardBody({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("px-5 py-4", className)}>{children}</div>;
}
