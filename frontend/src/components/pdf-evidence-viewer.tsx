"use client";

import { Minus, Plus } from "lucide-react";
import { useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { boxStyle, type PdfBox } from "@/lib/explorer";

// Must live in the module that renders <Document>; the bundler emits the worker from the pinned pdfjs-dist.
pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2];

/**
 * The one PDF component, for the documents preview, the pipeline explorer and the Chunk Inspector (later screens reuse it).
 * Load it with next/dynamic({ ssr: false }). `page` + `onPageChange` make the page controlled (otherwise it is internal);
 * `boxes` are page-fraction rectangles drawn as percentage overlays on their page; `unavailableReason` is shown when boxes cannot be drawn.
 */
export default function PdfEvidenceViewer({
  url,
  page: controlled,
  onPageChange,
  boxes = [],
  unavailableReason,
}: {
  url: string;
  page?: number;
  onPageChange?: (page: number) => void;
  boxes?: PdfBox[];
  unavailableReason?: string;
}) {
  const [pages, setPages] = useState(0);
  const [own, setOwn] = useState(1);
  const page = controlled ?? own;
  const setPage = (to: number) => {
    setOwn(to);
    onPageChange?.(to);
  };
  const [zoom, setZoom] = useState(2);
  const go = (to: number) => setPage(Math.max(1, Math.min(to, pages)));
  const zoomBy = (step: number) => setZoom((z) => Math.min(Math.max(0, z + step), ZOOMS.length - 1));

  return (
    <div role="group" aria-label="PDF preview" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={page <= 1} onClick={() => go(page - 1)}>
          Previous
        </Button>
        <label className="flex items-center gap-1 text-fg-2">
          Page
          <Input
            type="number"
            inputMode="numeric"
            min={1}
            max={pages || 1}
            value={page}
            onChange={(e) => go(Number(e.target.value) || 1)}
            className="h-8 w-16 max-md:h-10"
          />
          of {pages || "–"}
        </label>
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={page >= pages} onClick={() => go(page + 1)}>
          Next
        </Button>
        <Button variant="ghost" size="icon-sm" className="max-md:size-10" aria-label="Zoom out" disabled={zoom === 0} onClick={() => zoomBy(-1)}>
          <Minus aria-hidden="true" />
        </Button>
        <span className="text-fg-muted tabular-nums">{Math.round(ZOOMS[zoom] * 100)}%</span>
        <Button variant="ghost" size="icon-sm" className="max-md:size-10" aria-label="Zoom in" disabled={zoom === ZOOMS.length - 1} onClick={() => zoomBy(1)}>
          <Plus aria-hidden="true" />
        </Button>
      </div>
      {unavailableReason && <p className="text-meta text-fg-muted">{unavailableReason}</p>}
      <div className="max-h-[70vh] overflow-auto rounded-lg border border-line bg-card">
        <Document
          file={url}
          suspense={false}
          loading="Loading PDF…"
          error="Could not render this PDF. Download the original instead."
          onLoadSuccess={({ numPages }) => setPages(numPages)}
        >
          <Page pageNumber={page} scale={ZOOMS[zoom]} className="w-fit" renderTextLayer={false} renderAnnotationLayer={false}>
            <div aria-hidden="true" className="pointer-events-none absolute inset-0">
              {boxes
                .filter((box) => box.page === page)
                .map((box) => (
                  <div
                    key={box.id}
                    data-testid="bbox"
                    style={boxStyle(box.frac)}
                    className={`absolute border-brand bg-brand/10 ${box.selected ? "border-[3px]" : "border"}`}
                  >
                    {box.label && <span className="absolute -top-5 left-0 bg-brand px-1 text-meta text-canvas">{box.label}</span>}
                  </div>
                ))}
            </div>
          </Page>
        </Document>
      </div>
    </div>
  );
}
