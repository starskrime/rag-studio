export function MetricCard({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="rounded-lg border border-line bg-card px-3 py-2.5">
      <p className="text-meta text-fg-muted">{label}</p>
      <p className={value === "unavailable" ? "text-meta text-fg-2" : "text-metric font-bold"}>{value}</p>
      {hint && <p className="text-meta text-fg-2">{hint}</p>}
    </div>
  );
}
