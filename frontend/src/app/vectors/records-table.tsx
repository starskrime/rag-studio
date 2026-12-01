"use client";

import { Badge } from "@/components/ui/badge";
import { modalitiesOf, type VectorItem } from "@/lib/vectors";
import { cn } from "@/lib/utils";

const TH = "px-2 pb-1 text-left text-meta font-semibold text-fg-muted";

/** Records as a keyboard-navigable grid: one tab stop, arrow keys move between rows, Enter or Space selects. */
export function RecordsTable({
  items,
  filenames,
  selected,
  onSelect,
}: {
  items: VectorItem[];
  filenames: Map<string, string>;
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const stop = items.some((i) => i.id === selected) ? selected : items[0]?.id;
  function onKeyDown(event: React.KeyboardEvent<HTMLTableRowElement>, id: string) {
    const row = event.currentTarget;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelect(id);
    }
    const next = event.key === "ArrowDown" ? row.nextElementSibling : event.key === "ArrowUp" ? row.previousElementSibling : null;
    if (next instanceof HTMLElement) {
      event.preventDefault();
      next.focus();
    }
  }
  return (
    <div className="overflow-x-auto">
      <table role="grid" aria-label="Vector records" className="w-full min-w-[34rem] border-separate border-spacing-y-[5px]">
        <thead>
          <tr>
            <th scope="col" className={TH}>Vector id</th>
            <th scope="col" className={TH}>Modality</th>
            <th scope="col" className={TH}>Document</th>
            <th scope="col" className={TH}>Page</th>
            <th scope="col" className={TH}>Text</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const isSelected = item.id === selected;
            const document = filenames.get(String(item.metadata.document_id)) ?? "unknown";
            return (
              <tr
                key={item.id}
                tabIndex={item.id === stop ? 0 : -1}
                aria-selected={isSelected}
                onClick={() => onSelect(item.id)}
                onKeyDown={(event) => onKeyDown(event, item.id)}
                className={cn(
                  "h-[25px] cursor-pointer outline-none focus-visible:ring-2 focus-visible:ring-ring max-md:h-11 [&>td]:px-2 first:[&>td]:rounded-l-sm last:[&>td]:rounded-r-sm",
                  isSelected ? "bg-nav-active text-on-nav-active [&>td]:text-on-nav-active" : "bg-raised hover:bg-card",
                )}
              >
                <td className="max-w-28 truncate font-mono text-meta text-fg-2" title={item.id}>{item.id}</td>
                <td>
                  <span className="flex gap-1">
                    {modalitiesOf(item.metadata).map((m) => (
                      <Badge key={m} variant="outline" className="rounded-[5px] border-line bg-raised text-code-key">{m}</Badge>
                    ))}
                  </span>
                </td>
                <td className="max-w-36 truncate text-meta text-fg-2" title={document}>{document}</td>
                <td className="text-meta text-fg-2">{String(item.metadata.page_start ?? "-")}</td>
                <td className="max-w-64 truncate text-meta text-fg-2" title={item.document}>{item.document.slice(0, 120)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
