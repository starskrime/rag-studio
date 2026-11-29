"use client";

import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";

function JsonNode({ name, value }: { name?: string; value: unknown }) {
  const [open, setOpen] = useState(true);
  const key = name === undefined ? null : <span className="text-code-key">{name}: </span>;

  if (typeof value !== "object" || value === null) {
    const text = typeof value === "string" ? `"${value}"` : String(value);
    return (
      <div>
        {key}
        <span className={typeof value === "string" ? "text-code-string" : "text-fg-2"}>{text}</span>
      </div>
    );
  }

  const entries = Object.entries(value);
  const [begin, end] = Array.isArray(value) ? ["[", "]"] : ["{", "}"];
  if (entries.length === 0) {
    return (
      <div>
        {key}
        <span className="text-fg-muted">{begin}{end}</span>
      </div>
    );
  }
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="inline-flex items-center gap-1 rounded-sm hover:bg-raised"
      >
        <Chevron aria-hidden="true" className="size-3.5 text-fg-muted" />
        {key}
        <span className="text-fg-muted">{open ? begin : `${begin}${entries.length}${end}`}</span>
      </button>
      {open && (
        <div className="ml-4 border-l border-line pl-3">
          {entries.map(([childName, child]) => (
            <JsonNode key={childName} name={childName} value={child} />
          ))}
        </div>
      )}
      {open && <div className="pl-5 text-fg-muted">{end}</div>}
    </div>
  );
}

export function JsonViewer({ value }: { value: unknown }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-canvas p-3 font-mono text-meta">
      <JsonNode value={value} />
    </div>
  );
}
