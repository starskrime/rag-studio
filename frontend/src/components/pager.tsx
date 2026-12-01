import { Button } from "@/components/ui/button";

export function Pager({
  offset,
  shown,
  total,
  hasMore = false,
  pageSize,
  onChange,
}: {
  offset: number;
  shown: number;
  /** Null when the list is filtered and the count is unknown; `hasMore` then drives Next. */
  total: number | null;
  hasMore?: boolean;
  pageSize: number;
  onChange: (offset: number) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-3 text-meta text-fg-muted">
      <span>
        {offset + 1}-{offset + shown}{total !== null && ` of ${total}`}
      </span>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - pageSize))}>
          Previous
        </Button>
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={total === null ? !hasMore : offset + pageSize >= total} onClick={() => onChange(offset + pageSize)}>
          Next
        </Button>
      </div>
    </div>
  );
}
