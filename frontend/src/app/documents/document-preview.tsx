"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useState } from "react";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, parseJson, toApiError } from "@/lib/api";
import { documentFileUrl, formatBytes, type Doc } from "@/lib/documents";
import type { PdfBox } from "@/lib/explorer";
import { previewSrcDoc, sanitizeHtml } from "@/lib/sanitize-html";

// react-pdf touches browser-only APIs at import time, so it never renders on the server.
const PdfEvidenceViewer = dynamic(() => import("@/components/pdf-evidence-viewer"), { ssr: false, loading: () => <Skeleton className="h-64" /> });

export const TXT_CAP = 20_000;

async function fetchText(doc: Doc): Promise<string> {
  const response = await fetch(documentFileUrl(doc.id));
  const text = await response.text();
  if (response.ok) return text;
  throw toApiError(response.status, parseJson(text), response.headers, crypto.randomUUID());
}

/** The original file shown by format: PDF canvas, sandboxed HTML, plain text, or a DOCX placeholder (T08 owns DOCX text). */
export function DocumentPreview({ doc, ...pdf }: { doc: Doc; page?: number; onPageChange?: (page: number) => void; boxes?: PdfBox[]; unavailableReason?: string }) {
  const [showAll, setShowAll] = useState(false);
  const isText = doc.format === "html" || doc.format === "txt";
  const { data: text, error, refetch } = useQuery<string, ApiError>({
    queryKey: ["document-text", doc.id, doc.checksum],
    queryFn: () => fetchText(doc),
    enabled: isText,
  });

  if (doc.format === "pdf") return <PdfEvidenceViewer url={documentFileUrl(doc.id)} {...pdf} />;
  if (doc.format === "docx") {
    return (
      <div className="rounded-lg border border-line p-4 text-fg-2">
        <p className="font-semibold">Preview available after ingestion</p>
        <p className="text-fg-muted">
          {doc.filename}, {formatBytes(doc.size_bytes)}
        </p>
      </div>
    );
  }
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (text === undefined) return <Skeleton aria-busy="true" className="h-40" />;
  if (doc.format === "html") {
    return (
      <iframe
        sandbox=""
        title={`Preview of ${doc.filename}`}
        srcDoc={previewSrcDoc(sanitizeHtml(text))}
        className="h-96 w-full rounded-lg border border-line bg-white"
      />
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <pre className="max-h-96 overflow-auto rounded-lg border border-line bg-card p-3 font-mono text-meta whitespace-pre-wrap break-words">
        {showAll ? text : text.slice(0, TXT_CAP)}
      </pre>
      {!showAll && text.length > TXT_CAP && (
        <Button variant="outline" size="sm" className="w-fit max-md:h-10" onClick={() => setShowAll(true)}>
          Show more
        </Button>
      )}
    </div>
  );
}
