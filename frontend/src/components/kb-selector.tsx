"use client";

import { ChevronsUpDown } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SELECTOR_LIMIT, useSelectedKb } from "@/hooks/use-selected-kb";
import { hrefWithKb } from "@/lib/nav";
import { cn } from "@/lib/utils";

const triggerLabels = {
  none: "Select knowledge base",
  loading: "Loading...",
  error: "Knowledge bases unavailable",
  missing: "Knowledge base not found",
  found: "Select knowledge base",
} as const;

export function KbSelector() {
  const { kb, kbId, list, status, select } = useSelectedKb();
  const [open, setOpen] = useState(false);
  const items = list.data?.items ?? [];

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn("max-w-56 max-md:h-10", (status === "missing" || status === "error") && "border-error/40 text-error")}
          aria-label="Knowledge base"
        >
          <span className="truncate">{kb?.name ?? triggerLabels[status]}</span>
          <ChevronsUpDown aria-hidden="true" className="opacity-60" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-72">
        {status === "missing" && (
          <p role="alert" className="text-meta text-error">
            The knowledge base in the URL was not found. Pick another or manage them below.
          </p>
        )}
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
            {status !== "loading" && items.length === 0 && <li className="px-2 py-1 text-fg-muted">No knowledge bases yet</li>}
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
