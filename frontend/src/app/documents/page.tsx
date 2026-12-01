"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, Library } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { formatBytes, invalidateDocuments, listDocuments, loadSample, type DocCreated, type DocPage } from "@/lib/documents";
import { hrefWithKb } from "@/lib/nav";
import { isTerminal } from "@/lib/runs";
import { DocumentDetail } from "./document-detail";
import { UploadDialog } from "./upload-dialog";

const PAGE_SIZE = 50;

function Documents() {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { kbId, kb, status, refetch: refetchKb } = useSelectedKb();
  const docId = searchParams.get("doc");
  const [offset, setOffset] = useState(0);
  const [announcement, setAnnouncement] = useState("");

  function openDoc(id: string | null) {
    const params = new URLSearchParams(searchParams);
    if (id) params.set("doc", id);
    else params.delete("doc");
    router.replace(`${pathname}?${params}`);
  }

  const { data, error, isPending, refetch } = useQuery<DocPage, ApiError>({
    queryKey: ["documents", kbId, { limit: PAGE_SIZE, offset }],
    queryFn: () => listDocuments(kbId as string, { limit: PAGE_SIZE, offset }),
    enabled: status === "found",
    placeholderData: keepPreviousData,
    // Ingestion badges follow runs in flight.
    refetchInterval: (query) => (query.state.data?.items.some((doc) => doc.latest_run && !isTerminal(doc.latest_run.status)) ? 2000 : false),
  });

  const created = (result: DocCreated) => {
    setAnnouncement(`Uploaded ${result.document.filename}. Ingestion run started.`);
    openDoc(result.document.id);
  };

  const sample = useMutation<DocCreated, ApiError, void>({
    mutationFn: () => loadSample(kbId as string),
    onSuccess: (result) => {
      void invalidateDocuments(queryClient, kbId as string);
      created(result);
    },
  });

  const uploadButton = (
    <Button className="max-md:h-10">
      <FileUp aria-hidden="true" />
      Upload
    </Button>
  );
  const sampleButton = (
    <Button variant="outline" className="max-md:h-10" disabled={sample.isPending} onClick={() => sample.mutate()}>
      Load sample paper
    </Button>
  );
  const uploadDialog = kbId && (
    <UploadDialog
      kb={kbId}
      trigger={uploadButton}
      onUploaded={created}
      onVersioned={(id, version) => {
        setAnnouncement(`Version ${version.version_number} created`);
        openDoc(id);
      }}
    />
  );

  const header = (
    <PageHeader
      trail={[{ label: "Knowledge Bases", href: "/knowledge-bases" }, ...(kb ? [{ label: kb.name }] : []), { label: "Documents" }]}
      title="Documents"
      subtitle="Upload and manage the source files of this knowledge base"
      actions={
        status === "found" && (
          <>
            <Button asChild variant="outline" className="max-md:h-10">
              <Link href={hrefWithKb("/documents/index-variants", kbId)}>Index variants</Link>
            </Button>
            {sampleButton}
            {uploadDialog}
          </>
        )
      }
    />
  );

  if (status === "none" || status === "missing" || status === "error") {
    const unreachable = status === "error";
    return (
      <div className="flex flex-col gap-4">
        {header}
        <EmptyState
          title={status === "none" ? "Select a knowledge base" : unreachable ? "Could not load the knowledge base" : "Knowledge base not found"}
          description="Documents belong to a knowledge base. Pick one to see and upload its documents."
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
      {[0, 1, 2, 3].map((row) => (
        <Skeleton key={row} className="h-11" />
      ))}
    </div>
  ) : data.total === 0 ? (
    <EmptyState
      title="No documents yet"
      description="Upload a PDF, DOCX, HTML or TXT file, or load the sample paper to try the pipeline."
      action={
        <div className="flex flex-wrap justify-center gap-2">
          {uploadDialog}
          {sampleButton}
        </div>
      }
    />
  ) : (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full min-w-xl text-left">
          <thead className="border-b border-line text-meta text-fg-muted">
            <tr>
              {["Name", "Format", "Size", "Pages", "Upload", "Ingestion", "Versions", "Created"].map((label) => (
                <th key={label} className="px-3 py-2 font-medium">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.items.map((doc) => (
              <tr key={doc.id} aria-selected={doc.id === docId} className="border-b border-line last:border-b-0 aria-selected:bg-nav-active">
                <td className="max-w-56 px-3 py-2.5 font-semibold">
                  <button type="button" className="block max-w-full truncate text-left hover:underline max-md:min-h-10" title={doc.filename} onClick={() => openDoc(doc.id)}>
                    {doc.filename}
                  </button>
                </td>
                <td className="px-3 py-2.5">
                  <Badge variant="outline">{doc.format.toUpperCase()}</Badge>
                </td>
                <td className="px-3 py-2.5 whitespace-nowrap text-fg-2">{formatBytes(doc.size_bytes)}</td>
                <td className="px-3 py-2.5 text-fg-2">{doc.page_count ?? "–"}</td>
                <td className="px-3 py-2.5">
                  <span title={`${formatBytes(doc.size_bytes)}${doc.page_count ? `, ${doc.page_count} pages` : ""}`}>
                    <StatusBadge status="completed" />
                  </span>
                </td>
                <td className="px-3 py-2.5 whitespace-nowrap">
                  {doc.latest_run ? (
                    <Link href={`/pipeline?run=${doc.latest_run.id}`} className="inline-flex max-md:min-h-10 max-md:items-center">
                      <StatusBadge status={doc.latest_run.status} />
                    </Link>
                  ) : (
                    <span className="text-fg-muted">Not started</span>
                  )}
                </td>
                <td className="px-3 py-2.5 text-fg-2">{doc.version_count}</td>
                <td className="px-3 py-2.5 whitespace-nowrap text-fg-2">
                  <time dateTime={doc.created_at}>{new Date(doc.created_at).toLocaleString()}</time>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager offset={offset} shown={data.items.length} total={data.total} pageSize={PAGE_SIZE} onChange={setOffset} />
    </div>
  );

  const detail =
    kbId && docId ? (
      <DocumentDetail key={docId} kb={kbId} id={docId} onClose={() => openDoc(null)} onAnnounce={setAnnouncement} />
    ) : (
      <p className="text-fg-muted">Select a document to see its details.</p>
    );

  return (
    <div className="flex flex-col gap-4">
      {header}
      <StatusAnnouncer message={announcement} />
      {sample.error && <ErrorState error={sample.error} onRetry={() => sample.mutate()} />}
      {status === "loading" ? (
        <Skeleton aria-busy="true" className="h-44" />
      ) : (
        <SplitPane left={list} right={detail} tabLabels={["Documents", "Details"]} showRight={!!docId} />
      )}
    </div>
  );
}

// useSelectedKb reads the URL, which Next requires to sit under Suspense.
export default function DocumentsPage() {
  return (
    <Suspense>
      <Documents />
    </Suspense>
  );
}
