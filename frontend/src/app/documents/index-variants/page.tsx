"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Library } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { listVariants, type VariantPage } from "@/lib/index-variants";
import { hrefWithKb } from "@/lib/nav";
import { VariantDetail, variantBadge } from "./variant-detail";

const PAGE_SIZE = 50;

function IndexVariants() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { kbId, kb, status, refetch: refetchKb } = useSelectedKb();
  const variantId = searchParams.get("variant");
  const [offset, setOffset] = useState(0);
  const [announcement, setAnnouncement] = useState("");

  function openVariant(id: string | null) {
    const params = new URLSearchParams(searchParams);
    if (id) params.set("variant", id);
    else params.delete("variant");
    router.replace(`${pathname}?${params}`);
  }

  const { data, error, isPending, refetch } = useQuery<VariantPage, ApiError>({
    queryKey: ["index-variants", kbId, "list", { limit: PAGE_SIZE, offset }],
    queryFn: () => listVariants(kbId as string, { limit: PAGE_SIZE, offset }),
    enabled: status === "found",
    placeholderData: keepPreviousData,
    refetchInterval: (query) => (query.state.data?.items.some((v) => v.status === "building") ? 2000 : false),
  });

  const header = (
    <PageHeader
      trail={[
        { label: "Knowledge Bases", href: "/knowledge-bases" },
        ...(kb ? [{ label: kb.name }] : []),
        { label: "Documents", href: hrefWithKb("/documents", kbId) },
        { label: "Index variants" },
      ]}
      title="Index variants"
      subtitle="Each published index of this knowledge base stays available; choose which one chat reads"
    />
  );

  if (status === "none" || status === "missing" || status === "error") {
    const unreachable = status === "error";
    return (
      <div className="flex flex-col gap-4">
        {header}
        <EmptyState
          title={status === "none" ? "Select a knowledge base" : unreachable ? "Could not load the knowledge base" : "Knowledge base not found"}
          description="Index variants belong to a knowledge base. Pick one to see its indexes."
          action={
            unreachable ? (
              <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => refetchKb()}>
                Retry
              </Button>
            ) : (
              <Button asChild variant="outline" size="sm" className="max-md:h-10">
                <Link href="/knowledge-bases">
                  <Library aria-hidden="true" />
                  Choose a knowledge base
                </Link>
              </Button>
            )
          }
        />
      </div>
    );
  }

  const list = error ? (
    <ErrorState error={error} onRetry={() => refetch()} />
  ) : isPending ? (
    <div aria-busy="true" className="flex flex-col gap-2">
      {[0, 1, 2].map((row) => (
        <Skeleton key={row} className="h-11" />
      ))}
    </div>
  ) : data.total === 0 ? (
    <EmptyState
      title="No index variants yet"
      description="An index variant is published when a document finishes the pipeline."
      action={
        <Button asChild size="sm" className="max-md:h-10">
          <Link href={hrefWithKb("/documents", kbId)}>Upload a document</Link>
        </Button>
      }
    />
  ) : (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full min-w-xl text-left">
          <thead className="border-b border-line text-meta text-fg-muted">
            <tr>
              {["Version", "Status", "Model", "Dimensions", "Metric", "Records", "Tokens", "Published", "Chat"].map((label) => (
                <th key={label} className="px-3 py-2 font-medium">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.items.map((v) => (
              <tr key={v.id} aria-selected={v.id === variantId} className="border-b border-line last:border-b-0 aria-selected:bg-nav-active">
                <td className="px-3 py-2.5 font-semibold">
                  <button type="button" className="text-left hover:underline max-md:min-h-10" onClick={() => openVariant(v.id)}>
                    v{v.revision}
                  </button>
                </td>
                <td className="px-3 py-2.5 whitespace-nowrap">
                  {variantBadge(v.status)}
                  {v.diagnostic && (
                    <Badge variant="outline" className="ml-1">
                      diagnostic
                    </Badge>
                  )}
                </td>
                <td className="px-3 py-2.5 whitespace-nowrap text-fg-2">{v.embedding_model}</td>
                <td className="px-3 py-2.5 text-fg-2">{v.embedding_dimensions}</td>
                <td className="px-3 py-2.5 text-fg-2">{v.distance_metric}</td>
                <td className="px-3 py-2.5 text-fg-2">{v.record_count}</td>
                <td className="px-3 py-2.5 whitespace-nowrap text-fg-2">{(v.usage?.tokens_estimated ?? 0).toLocaleString()} (estimated), {(v.usage?.reused_count ?? 0).toLocaleString()} reused</td>
                <td className="px-3 py-2.5 whitespace-nowrap text-fg-2">{v.published_at ? <time dateTime={v.published_at}>{new Date(v.published_at).toLocaleString()}</time> : "–"}</td>
                <td className="px-3 py-2.5">{v.is_chat_selected && (
                    <Badge asChild>
                      <Link href={hrefWithKb("/chat", kbId)} aria-label="Open chat on this knowledge base">
                        Chat
                      </Link>
                    </Badge>
                  )}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager offset={offset} shown={data.items.length} total={data.total} pageSize={PAGE_SIZE} onChange={setOffset} />
    </div>
  );

  const detail =
    kbId && variantId ? (
      <VariantDetail key={variantId} kb={kbId} id={variantId} onClose={() => openVariant(null)} onAnnounce={setAnnouncement} />
    ) : (
      <p className="text-fg-muted">Select a version to see its details.</p>
    );

  return (
    <div className="flex flex-col gap-4">
      {header}
      <StatusAnnouncer message={announcement} />
      {status === "loading" ? <Skeleton aria-busy="true" className="h-44" /> : <SplitPane left={list} right={detail} tabLabels={["Variants", "Details"]} showRight={!!variantId} />}
    </div>
  );
}

// useSelectedKb reads the URL, which Next requires to sit under Suspense.
export default function IndexVariantsPage() {
  return (
    <Suspense>
      <IndexVariants />
    </Suspense>
  );
}
