"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import dynamic from "next/dynamic";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { listDocuments, type DocPage } from "@/lib/documents";
import type { Anchor, ManifestEntry } from "@/lib/evaluation-datasets";
import { Field, SELECT } from "../field";

// react-pdf touches browser-only APIs at import time, so it never renders on the server.
const PdfEvidenceViewer = dynamic(() => import("@/components/pdf-evidence-viewer"), { ssr: false, loading: () => <Skeleton className="h-64" /> });

const KB_DOCS_LIMIT = 200;
const ELEMENT_KINDS = ["figure", "table", "equation", "text"] as const;
const BBOX_KEYS = ["x0", "y0", "x1", "y1"] as const;
const NO_BBOX = { x0: 0, y0: 0, x1: 0, y1: 0 };

/** The evidence anchors of one case: document (from the manifest or the selected knowledge base), page, section, element, quote, bbox. */
export function AnchorEditor({
  anchors,
  manifest,
  kbId,
  onChange,
  onAddDocument,
}: {
  anchors: Anchor[];
  manifest: ManifestEntry[];
  kbId: string | null;
  onChange: (anchors: Anchor[]) => void;
  onAddDocument: (entry: ManifestEntry) => void;
}) {
  const [previewing, setPreviewing] = useState<number | null>(null);
  const kbDocs = useQuery<DocPage, ApiError>({
    queryKey: ["documents", kbId, "anchors"],
    queryFn: () => listDocuments(kbId as string, { limit: KB_DOCS_LIMIT }),
    enabled: !!kbId,
  });
  const docs = kbDocs.data?.items ?? [];
  const addable = docs.filter((d) => !manifest.some((m) => m.document_sha256 === d.checksum));

  const patch = (index: number, change: Partial<Anchor>) => onChange(anchors.map((a, i) => (i === index ? { ...a, ...change } : a)));
  const number = (raw: string) => (raw === "" ? null : Number(raw));

  return (
    <fieldset className="flex min-w-0 flex-col gap-3">
      <legend className="text-meta font-bold text-fg">Evidence anchors</legend>
      {anchors.map((anchor, index) => {
        const doc = docs.find((d) => d.checksum === anchor.document_sha256);
        const known = manifest.some((m) => m.document_sha256 === anchor.document_sha256);
        const bbox = anchor.bbox ?? NO_BBOX;
        return (
          <div key={index} className="flex flex-col gap-2 rounded-md border border-line bg-card p-2">
            <div className="flex items-center justify-between gap-2">
              <p className="text-meta font-semibold text-code-key">Anchor {index + 1}</p>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="max-md:h-10"
                onClick={() => {
                  setPreviewing(null);
                  onChange(anchors.filter((_, i) => i !== index));
                }}
              >
                <Trash2 aria-hidden="true" />
                Remove anchor {index + 1}
              </Button>
            </div>
            <Field label="Document">
              <select className={SELECT} value={anchor.document_sha256} onChange={(event) => patch(index, { document_sha256: event.target.value })}>
                {!known && <option value={anchor.document_sha256}>{anchor.document_sha256.slice(0, 12) || "(none)"}</option>}
                {manifest.map((m) => (
                  <option key={m.document_sha256} value={m.document_sha256}>
                    {m.filename}
                  </option>
                ))}
              </select>
            </Field>
            {kbId && kbDocs.data && !doc && (
              <p role="status" className="text-meta text-warning">
                This document is not in the selected knowledge base, so its page cannot be previewed here.
              </p>
            )}
            <div className="grid grid-cols-2 gap-2">
              <Field label="Page">
                <Input type="number" min={1} className="max-md:h-10" value={anchor.page ?? ""} onChange={(event) => patch(index, { page: number(event.target.value) })} />
              </Field>
              <Field label="Section">
                <Input className="max-md:h-10" value={anchor.section ?? ""} onChange={(event) => patch(index, { section: event.target.value || null })} />
              </Field>
              <Field label="Element">
                <select
                  className={SELECT}
                  value={anchor.element?.kind ?? ""}
                  onChange={(event) =>
                    patch(index, { element: event.target.value ? { kind: event.target.value as (typeof ELEMENT_KINDS)[number], label: anchor.element?.label ?? null } : null })
                  }
                >
                  <option value="">None</option>
                  {ELEMENT_KINDS.map((kind) => (
                    <option key={kind}>{kind}</option>
                  ))}
                </select>
              </Field>
              <Field label="Element label">
                <Input
                  className="max-md:h-10"
                  disabled={!anchor.element}
                  value={anchor.element?.label ?? ""}
                  onChange={(event) => anchor.element && patch(index, { element: { ...anchor.element, label: event.target.value || null } })}
                />
              </Field>
            </div>
            <Field label="Quote (verbatim from the page)">
              <Textarea className="rounded-sm bg-canvas font-mono" value={anchor.quote ?? ""} onChange={(event) => patch(index, { quote: event.target.value || null })} />
            </Field>
            <div className="grid grid-cols-4 gap-2">
              {BBOX_KEYS.map((key) => (
                <Field key={key} label={`bbox ${key}`}>
                  <Input
                    type="number"
                    step="any"
                    min={0}
                    className="max-md:h-10"
                    value={anchor.bbox?.[key] ?? ""}
                    onChange={(event) => {
                      const next = { ...bbox, [key]: Number(event.target.value) };
                      patch(index, { bbox: BBOX_KEYS.every((k) => next[k] === 0) ? null : next });
                    }}
                  />
                </Field>
              ))}
            </div>
            {doc?.format === "pdf" && anchor.page && (
              <div className="flex flex-col gap-2">
                <Button type="button" variant="outline" size="sm" className="w-fit max-md:h-10" aria-expanded={previewing === index} onClick={() => setPreviewing(previewing === index ? null : index)}>
                  Preview page {anchor.page}
                </Button>
                {previewing === index && (
                  <PdfEvidenceViewer
                    url={`/api/v1/documents/${encodeURIComponent(doc.id)}/file`}
                    page={anchor.page}
                    onPageChange={(page) => patch(index, { page })}
                    unavailableReason="The evidence box is not drawn: the page size is not known here."
                  />
                )}
              </div>
            )}
          </div>
        );
      })}
      <div className="flex flex-wrap items-end gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="max-md:h-10"
          disabled={manifest.length === 0}
          title={manifest.length === 0 ? "Add a document from the knowledge base first" : undefined}
          onClick={() => onChange([...anchors, { document_sha256: manifest[0].document_sha256, page: null, section: null, element: null, bbox: null, quote: null }])}
        >
          <Plus aria-hidden="true" />
          Add anchor
        </Button>
        {kbId && (
          <Field label="Add document from knowledge base">
            <select
              className={SELECT}
              value=""
              onChange={(event) => {
                const doc = addable.find((d) => d.id === event.target.value);
                if (doc) onAddDocument({ document_sha256: doc.checksum, filename: doc.filename, format: doc.format });
              }}
            >
              <option value="">{kbDocs.isPending ? "Loading" : addable.length ? "Choose a document" : "No more documents"}</option>
              {addable.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.filename}
                </option>
              ))}
            </select>
          </Field>
        )}
        {!kbId && <p className="text-meta text-fg-muted">Select a knowledge base to add its documents to the manifest.</p>}
      </div>
    </fieldset>
  );
}
