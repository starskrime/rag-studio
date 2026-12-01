export type IssueRow = { row: number | string | null; field: string | null; message: string };

/** Row / field / message list of import and save problems; focusable so a keyboard can scroll it. */
export function IssueTable({ issues, label = "Import errors" }: { issues: IssueRow[]; label?: string }) {
  return (
    <div
      tabIndex={0}
      aria-label={label}
      className="max-h-56 overflow-auto rounded-md border border-line bg-panel p-2 focus-visible:ring-2 focus-visible:ring-ring"
    >
      <table className="w-full min-w-md border-separate border-spacing-y-1 text-left text-meta">
        <thead className="text-fg-muted">
          <tr>
            <th className="px-2 font-medium">Row</th>
            <th className="px-2 font-medium">Field</th>
            <th className="px-2 font-medium">Message</th>
          </tr>
        </thead>
        <tbody>
          {issues.map((issue, index) => (
            <tr key={index} className="bg-raised">
              <td className="rounded-l-sm px-2 py-1.5 text-code-key">{issue.row ?? "-"}</td>
              <td className="px-2 py-1.5">{issue.field ?? "-"}</td>
              <td className="rounded-r-sm px-2 py-1.5 text-error">{issue.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
