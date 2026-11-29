"use client";

import { Hexagon, PanelLeft } from "lucide-react";
import { useSyncExternalStore, type ReactNode } from "react";
import { NavList } from "@/components/nav-list";
import { Button } from "@/components/ui/button";
import { TooltipProvider } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

// Sidebar collapse state: persisted in localStorage, but the shell renders fine when storage is blocked.
const STORAGE_KEY = "sidebar-collapsed";
const listeners = new Set<() => void>();
let collapsedState: boolean | undefined;

function getCollapsed() {
  if (collapsedState === undefined) {
    try {
      collapsedState = localStorage.getItem(STORAGE_KEY) === "1";
    } catch {
      collapsedState = false;
    }
  }
  return collapsedState;
}

function toggleCollapsed() {
  collapsedState = !getCollapsed();
  try {
    localStorage.setItem(STORAGE_KEY, collapsedState ? "1" : "0");
  } catch {
    // Storage is unavailable: the choice lasts for this page view only.
  }
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => listeners.delete(notify);
}

export function AppShell({ children, selector }: { children: ReactNode; selector?: ReactNode }) {
  const collapsed = useSyncExternalStore(subscribe, getCollapsed, () => false);

  return (
    <TooltipProvider>
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-brand px-3 py-2 text-canvas focus:not-sr-only focus:absolute focus:left-2 focus:top-2"
      >
        Skip to content
      </a>
      <div className="flex h-dvh overflow-hidden">
        <aside
          className={cn(
            "hidden shrink-0 flex-col border-r border-line bg-panel xl:flex",
            collapsed ? "w-rail" : "w-sidebar",
          )}
        >
          <div className={cn("flex h-12 items-center gap-3 px-4", collapsed && "justify-center px-0")}>
            <Hexagon className="size-5 shrink-0 text-brand" aria-hidden />
            {!collapsed && (
              <div className="min-w-0 leading-tight">
                <div className="truncate text-base font-bold">RAG Studio</div>
                <div className="text-[10px] text-fg-muted">MULTIMODAL AI PLATFORM</div>
              </div>
            )}
          </div>
          <nav aria-label="Primary" className="flex-1 overflow-y-auto p-2">
            <NavList collapsed={collapsed} />
          </nav>
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line px-4">
            <Button
              variant="ghost"
              size="icon"
              className="hidden xl:inline-flex"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={toggleCollapsed}
            >
              <PanelLeft aria-hidden />
            </Button>
            <div className="ml-auto flex items-center gap-3">{selector}</div>
          </header>
          <main id="main" className="flex-1 overflow-auto p-6">
            {children}
          </main>
        </div>
      </div>
    </TooltipProvider>
  );
}
