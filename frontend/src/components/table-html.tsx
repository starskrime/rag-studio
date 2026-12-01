import { sanitizeHtml } from "@/lib/sanitize-html";

// The only place document-derived HTML reaches the DOM: always sanitized first.
export function TableHtml({ html }: { html: string }) {
  return (
    <div
      className="overflow-x-auto"
      dangerouslySetInnerHTML={{ __html: sanitizeHtml(html, ["style"]) }}
    />
  );
}
