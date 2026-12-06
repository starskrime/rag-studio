"use client";

import { Hexagon, PanelLeft } from "lucide-react";
import { Suspense, useState, useSyncExternalStore, type ReactNode } from "react";
import { NavList } from "@/components/nav-list";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useMediaQuery, WIDE_QUERY } from "@/hooks/use-media-query";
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

export function AppShell({ children, selector, notice }: { children: ReactNode; selector?: ReactNode; notice?: ReactNode }) {
  const collapsed = useSyncExternalStore(subscribe, getCollapsed, () => false);
  const [navOpen, setNavOpen] = useState(false);

  // The permanent sidebar takes over at 1280, so a Sheet left open must close.
  const wide = useMediaQuery(WIDE_QUERY);
  if (wide && navOpen) setNavOpen(false);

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
            "group/rail hidden w-rail shrink-0 flex-col bg-panel md:flex",
            collapsed ? "xl:w-rail" : "xl:w-sidebar",
          )}
          data-rail
          data-collapsed={collapsed || undefined}
        >
          <div
            className={cn(
              "flex h-12 items-center gap-3 px-4 max-xl:justify-center max-xl:px-0",
              collapsed && "justify-center px-0",
            )}
          >
            <Hexagon className="size-5 shrink-0 text-brand" aria-hidden />
            {!collapsed && (
              <div className="min-w-0 leading-tight max-xl:hidden">
                <div className="truncate text-base font-bold">RAG Studio</div>
                <div className="text-[10px] text-fg-muted">MULTIMODAL RAG PLATFORM</div>
              </div>
            )}
          </div>
          <div className="px-2 pt-2">{selector}</div>
          <nav aria-label="Primary" className="flex-1 overflow-y-auto p-2">
            <Suspense>
              <NavList collapsed={collapsed} />
            </Suspense>
          </nav>
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line px-4">
            <Sheet open={navOpen} onOpenChange={setNavOpen}>
              <SheetTrigger asChild>
                <Button variant="ghost" size="icon" className="max-md:size-10 xl:hidden" aria-label="Open navigation">
                  <PanelLeft aria-hidden />
                </Button>
              </SheetTrigger>
              <SheetContent side="left" className="gap-0 p-0 data-[side=left]:w-sidebar" showCloseButton={false}>
                <SheetTitle className="sr-only">Navigation</SheetTitle>
                <SheetDescription className="sr-only">Primary navigation</SheetDescription>
                <div className="px-2 pt-4">{selector}</div>
                <nav aria-label="Primary" className="flex-1 overflow-y-auto p-2">
                  <Suspense>
                    <NavList tooltips={false} onNavigate={() => setNavOpen(false)} />
                  </Suspense>
                </nav>
              </SheetContent>
            </Sheet>
            <Button
              variant="ghost"
              size="icon"
              className="hidden xl:inline-flex"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={toggleCollapsed}
            >
              <PanelLeft aria-hidden />
            </Button>
          </header>
          {notice}
          <main id="main" tabIndex={-1} className="flex-1 overflow-auto p-6 outline-none">
            {children}
          </main>
        </div>
      </div>
    </TooltipProvider>
  );
}
