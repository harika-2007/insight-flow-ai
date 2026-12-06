import type { ReactNode } from "react";

import type { Route } from "../../hooks/useHashRoute";
import type { PlatformStatus } from "../../hooks/useReadiness";
import { cn } from "../../lib/cn";
import { Badge, StatusDot } from "../ui/Badge";
import { Icon, type IconName } from "../ui/Icon";

interface NavItem {
  label: string;
  icon: IconName;
}

interface RoutedNavItem extends NavItem {
  route: Route;
}

const routedNavigation: RoutedNavItem[] = [
  { label: "Overview", icon: "overview", route: "overview" },
  { label: "SQL Intelligence", icon: "insight", route: "sql" },
  { label: "Knowledge Intelligence", icon: "sources", route: "knowledge" },
];

const plannedNavigation: NavItem[] = [
  { label: "Agents", icon: "agents" },
  { label: "Reports", icon: "reports" },
  { label: "Settings", icon: "settings" },
];

export function AppShell({
  status,
  route,
  onNavigate,
  children,
}: {
  status: PlatformStatus;
  route: Route;
  onNavigate: (next: Route) => void;
  children: ReactNode;
}) {
  const environment = status.identity?.environment ?? "unknown";
  const apiReachable = status.identity !== null;

  return (
    <div className="min-h-screen bg-canvas lg:grid lg:grid-cols-[16rem_1fr]">
      <aside className="hidden border-r border-beige-200 bg-ivory-100/80 lg:flex lg:flex-col">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <span
            className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-bronze-400 to-bronze-600 text-sm font-semibold text-ivory-50 shadow-sm"
            aria-hidden="true"
          >
            IF
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold tracking-tight text-ink-900">InsightFlow AI</p>
            <p className="text-[11px] text-taupe-500">Enterprise intelligence</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3" aria-label="Primary">
          {routedNavigation.map((item) => {
            const active = item.route === route;
            return (
              <button
                key={item.label}
                type="button"
                onClick={() => onNavigate(item.route)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors",
                  active
                    ? "bg-surface font-medium text-ink-900 shadow-sm ring-1 ring-beige-200"
                    : "text-taupe-600 hover:bg-beige-100/70 hover:text-ink-800",
                )}
              >
                <Icon name={item.icon} className="size-4 shrink-0" />
                <span className="flex-1">{item.label}</span>
              </button>
            );
          })}

          {plannedNavigation.map((item) => (
            <div
              key={item.label}
              className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] text-taupe-400"
            >
              <Icon name={item.icon} className="size-4 shrink-0" />
              <span className="flex-1">{item.label}</span>
              <span className="rounded-full bg-beige-200/70 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-taupe-500">
                Soon
              </span>
            </div>
          ))}
        </nav>

        <div className="m-3 rounded-xl border border-beige-200 bg-surface/70 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-taupe-500">
            Milestone 3
          </p>
          <p className="mt-1 text-xs leading-relaxed text-taupe-600">
            Knowledge Intelligence: uploaded documents are parsed, chunked and embedded, and every
            answer cites the document and page it came from.
          </p>
        </div>
      </aside>

      <div className="flex min-h-screen flex-col">
        <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-beige-200 bg-canvas/85 px-5 py-3 backdrop-blur">
          <div className="flex items-center gap-3">
            <span className="text-sm font-medium text-ink-900 lg:hidden">InsightFlow AI</span>
            <Badge tone="neutral" className="hidden sm:inline-flex">
              Environment · {environment}
            </Badge>
            <nav className="flex gap-1 lg:hidden" aria-label="Primary">
              {routedNavigation.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  onClick={() => onNavigate(item.route)}
                  aria-current={item.route === route ? "page" : undefined}
                  className={cn(
                    "rounded-lg px-2 py-1 text-xs font-medium",
                    item.route === route
                      ? "bg-surface text-ink-900 ring-1 ring-beige-200"
                      : "text-taupe-600",
                  )}
                >
                  {item.label}
                </button>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-2 text-xs text-taupe-600">
            <StatusDot tone={apiReachable ? "sage" : status.loading ? "bronze" : "terracotta"} />
            <span>
              {status.loading
                ? "Contacting API"
                : apiReachable
                  ? "API reachable"
                  : "API unreachable"}
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8">{children}</main>

        <footer className="border-t border-beige-200 px-5 py-4 text-[11px] text-taupe-500">
          InsightFlow AI — Milestone 3: Knowledge Intelligence. Answers cite the uploaded
          documents; nothing is simulated.
        </footer>
      </div>
    </div>
  );
}
