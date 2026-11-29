import { Button } from "@/components/ui/button";

export function Pager({
  offset,
  shown,
  total,
  pageSize,
  onChange,
}: {
  offset: number;
  shown: number;
  total: number;
  pageSize: number;
  onChange: (offset: number) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-3 text-meta text-fg-muted">
      <span>
        {offset + 1}-{offset + shown} of {total}
      </span>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - pageSize))}>
          Previous
        </Button>
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={offset + pageSize >= total} onClick={() => onChange(offset + pageSize)}>
          Next
        </Button>
      </div>
    </div>
  );
}
