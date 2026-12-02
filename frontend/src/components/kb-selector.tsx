"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronsUpDown, Library } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import { listKbs, type ApiError, type KbPage } from "@/lib/api";
import { hrefWithKb } from "@/lib/nav";
import { cn } from "@/lib/utils";

const SELECTOR_LIMIT = 200;

const triggerLabels = {
  none: "Select knowledge base",
  loading: "Loading...",
  error: "Knowledge base unavailable",
  missing: "Knowledge base not found",
  found: "Select knowledge base",
} as const;

/** Shown under the header whenever `?kb=` names a knowledge base that does not exist. */
export function KbNotFoundNotice() {
  const { status } = useSelectedKb();
  if (status !== "missing") return null;
  return (
    <p role="alert" className="border-b border-error/40 bg-card px-6 py-2 text-meta text-error">
      The knowledge base in the URL was not found.{" "}
      <Link href={"/knowledge-bases"} className="text-brand underline">
        Manage knowledge bases
      </Link>{" "}
      to pick another.
    </p>
  );
}

export function KbSelector() {
  const { kb, kbId, status, select } = useSelectedKb();
  const list = useQuery<KbPage, ApiError>({ queryKey: ["kbs", "selector"], queryFn: () => listKbs({ limit: SELECTOR_LIMIT }) });
  const [open, setOpen] = useState(false);
  const items = list.data?.items ?? [];
  // Pages open on the first knowledge base instead of an empty "select one" state.
  const first = list.data?.items[0]?.id;
  useEffect(() => {
    if (!kbId && first) select(first);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- select is a new function each render
  }, [kbId, first]);
  const label = kb?.name ?? triggerLabels[status];

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn(
            // In the shell's icon rail (below 1280, or collapsed) only the icon shows; the drawer shows the full trigger.
            "w-full max-md:h-10 max-xl:group-data-rail/rail:px-0 group-data-collapsed/rail:px-0",
            (status === "missing" || status === "error") && "border-error/40 text-error",
          )}
          aria-label={`Knowledge base: ${label}`}
          title={label}
        >
          <Library aria-hidden="true" className="text-brand" />
          <span className="flex-1 truncate text-left max-xl:group-data-rail/rail:hidden group-data-collapsed/rail:hidden">
            {label}
          </span>
          <ChevronsUpDown aria-hidden="true" className="opacity-60 max-xl:group-data-rail/rail:hidden group-data-collapsed/rail:hidden" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-72">
        {list.error ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : (
          <ul aria-label="Knowledge bases" className="flex max-h-72 flex-col gap-0.5 overflow-y-auto">
            {items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  aria-current={item.id === kbId ? "true" : undefined}
                  className={cn(
                    "flex h-8 w-full items-center truncate rounded-md px-2 text-left max-md:h-10",
                    item.id === kbId ? "bg-nav-active text-on-nav-active" : "hover:bg-card",
                  )}
                  onClick={() => {
                    select(item.id);
                    setOpen(false);
                  }}
                >
                  <span className="truncate">{item.name}</span>
                </button>
              </li>
            ))}
            {!list.isPending && items.length === 0 && <li className="px-2 py-1 text-fg-muted">No knowledge bases yet</li>}
          </ul>
        )}
        {(list.data?.total ?? 0) > SELECTOR_LIMIT && (
          <p className="text-meta text-fg-muted">Showing {SELECTOR_LIMIT} of {list.data?.total}; refine in Knowledge Bases.</p>
        )}
        <Link href={hrefWithKb("/knowledge-bases", kbId)} onClick={() => setOpen(false)} className="rounded-md px-2 py-1.5 text-brand hover:bg-card">
          Manage knowledge bases
        </Link>
      </PopoverContent>
    </Popover>
  );
}
