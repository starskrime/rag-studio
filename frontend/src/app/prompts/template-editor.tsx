import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { issuesByField, type Issue, type Template } from "@/lib/prompts";

const NOTE_MAX = 500;
const FIELDS = [
  { field: "system", label: "System prompt" },
  { field: "user", label: "User prompt" },
] as const;

/** The two template textareas, the read-only boundary the server appends, a note and Save. */
export function TemplateEditor({
  draft,
  onChange,
  issues,
  boundary,
  onSave,
  saving,
  canSave,
  error,
  note,
  onNote,
}: {
  draft: Template;
  onChange: (next: Template) => void;
  issues: Issue[];
  boundary: string;
  onSave: () => void;
  saving: boolean;
  canSave: boolean;
  error: string | null;
  note: string;
  onNote: (note: string) => void;
}) {
  const grouped = issuesByField(issues);
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        onSave();
      }}
    >
      {FIELDS.map(({ field, label }) => (
        <div key={field} className="flex flex-col gap-1.5">
          <Label htmlFor={`template-${field}`}>{label}</Label>
          <Textarea
            id={`template-${field}`}
            className="min-h-32 font-mono text-meta md:text-meta"
            value={draft[field]}
            spellCheck={false}
            aria-invalid={grouped[field].length > 0}
            aria-describedby={`template-${field}-issues`}
            onChange={(event) => onChange({ ...draft, [field]: event.target.value })}
          />
          <ul id={`template-${field}-issues`} className="flex flex-col gap-0.5 text-meta text-error">
            {grouped[field].map((issue) => (
              <li key={`${issue.code}-${issue.position}`}>{issue.message}</li>
            ))}
          </ul>
          {field === "system" && boundary && (
            <div className="flex flex-col gap-1">
              <p className="text-meta text-fg-muted">Fixed boundary: read-only, appended by the server</p>
              <pre
                aria-label="Fixed boundary"
                className="rounded-lg border border-line bg-card p-3 font-mono text-meta whitespace-pre-wrap break-words text-fg-2"
              >
                {boundary}
              </pre>
            </div>
          )}
        </div>
      ))}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="template-note">Note</Label>
        <Input
          id="template-note"
          className="max-md:h-10"
          value={note}
          maxLength={NOTE_MAX}
          placeholder="What changed and why"
          onChange={(event) => onNote(event.target.value)}
        />
      </div>
      {error && (
        <p role="alert" className="text-meta text-error">
          {error}
        </p>
      )}
      <div>
        <Button type="submit" className="max-md:h-10" disabled={!canSave || saving}>
          Save revision
        </Button>
      </div>
    </form>
  );
}
