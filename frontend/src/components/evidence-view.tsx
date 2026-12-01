"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { DocumentPreview } from "@/app/documents/document-preview";
import { ErrorState } from "@/components/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { getDocument, type DocDetail } from "@/lib/documents";
import type { PdfBox } from "@/lib/explorer";

/**
 * The original document with the evidence highlighted: PDFs open on `page` with `boxes`; other formats show the
 * sandboxed preview (D23) and `caption`, since the iframe cannot scroll to an offset. Mount with a `key` per selection.
 */
export function EvidenceView({ documentId, page, boxes, boxesUnavailable, caption }: { documentId: string; page?: number; boxes: PdfBox[]; boxesUnavailable: boolean; caption?: string }) {
  const [manual, setManual] = useState<number>();
  const doc = useQuery<DocDetail, ApiError>({ queryKey: ["document", documentId], queryFn: () => getDocument(documentId) });
  if (doc.error) return <ErrorState error={doc.error} onRetry={() => void doc.refetch()} />;
  if (!doc.data) return <Skeleton aria-busy="true" className="h-64" />;
  return (
    <div className="flex flex-col gap-2">
      <DocumentPreview
        doc={doc.data}
        page={manual ?? page}
        onPageChange={setManual}
        boxes={boxes}
        unavailableReason={doc.data.format === "pdf" && boxesUnavailable ? "Some boxes are unavailable (rotated page or no coordinates)." : undefined}
      />
      {doc.data.format !== "pdf" && caption && <p className="whitespace-pre-wrap break-words rounded-md border border-line p-2 text-meta text-fg-2">{caption}</p>}
    </div>
  );
}
