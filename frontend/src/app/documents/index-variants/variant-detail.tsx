"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { ErrorState } from "@/components/error-state";
import { JsonViewer } from "@/components/json-viewer";
import { StatusBadge, type Status } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { getVariant, invalidateVariants, purgeVariant, selectChatVariant, type VariantDetail as Detail, type VariantStatus } from "@/lib/index-variants";

const badgeStatus: Record<VariantStatus, Status> = { building: "running", ready: "completed", failed: "failed", purged: "cancelled" };

/** The real variant status is the label; the colour comes from the shared run status. */
export const variantBadge = (status: VariantStatus) => <StatusBadge status={badgeStatus[status]} label={status} />;

/** Fields, chat selection and purge for one index variant. */
export function VariantDetail({ kb, id, onClose, onAnnounce }: { kb: string; id: string; onClose: () => void; onAnnounce: (message: string) => void }) {
  const queryClient = useQueryClient();
  const [acknowledged, setAcknowledged] = useState(false);
  const [typedName, setTypedName] = useState("");
  const { data: v, error, refetch } = useQuery<Detail, ApiError>({
    queryKey: ["index-variants", kb, "detail", id],
    queryFn: () => getVariant(id),
    refetchInterval: (query) => (query.state.data?.status === "building" ? 2000 : false),
  });

  const select = useMutation<unknown, ApiError, void>({
    mutationFn: () => selectChatVariant(kb, id),
    onSuccess: () => {
      void invalidateVariants(queryClient, kb);
      onAnnounce(`Version v${v?.revision} is now used by chat`);
    },
  });

  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (!v) return <Skeleton aria-busy="true" className="h-40" />;
  if (v.knowledge_base_id !== kb) return <p role="alert" className="text-fg-2">This index version is not in this knowledge base.</p>;

  const purge = async () => {
    await purgeVariant(id, typedName);
    await invalidateVariants(queryClient, kb);
    onAnnounce(`Version v${v.revision} purged`);
  };
  const rows: [string, ReactNode][] = [
    ["Status", variantBadge(v.status)],
    ["Collection", <code key="c" className="font-mono break-all">{v.collection_name}</code>],
    ["Records", v.record_count],
    ["Chroma count", v.chroma_count ?? "unavailable"],
    ["Model", `${v.embedding_model}, ${v.embedding_dimensions} dimensions`],
    ["Metric", v.configuration?.space ? `${v.distance_metric} (Chroma space ${v.configuration.space})` : v.distance_metric],
    ["Tokens", `${(v.usage?.tokens_estimated ?? 0).toLocaleString()} (estimated), ${(v.usage?.reused_count ?? 0).toLocaleString()} reused`],
    ["Usage note", "Estimated with tiktoken, not provider usage"],
    ["Published", v.published_at ? new Date(v.published_at).toLocaleString() : "–"],
  ];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-2">
        <h2 className="min-w-0 text-body font-semibold">
          Version v{v.revision} {v.is_chat_selected && <Badge>Chat</Badge>}
        </h2>
        <Button variant="ghost" size="icon-sm" className="max-md:size-10" aria-label="Close details" onClick={onClose}>
          <X aria-hidden="true" />
        </Button>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-fg-2">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-fg-muted">{label}</dt>
            <dd className="min-w-0">{value}</dd>
          </div>
        ))}
      </dl>
      <section aria-labelledby="manifest-heading" className="flex flex-col gap-1">
        <h3 id="manifest-heading" className="font-semibold">
          Source documents
        </h3>
        <ul className="text-fg-2">
          {v.source_manifest.map((m) => (
            <li key={m.document_id} className="break-words">
              {m.filename}
            </li>
          ))}
        </ul>
      </section>
      {v.validation_report && (
        <section aria-labelledby="validation-heading" className="flex flex-col gap-1">
          <h3 id="validation-heading" className="font-semibold">
            Validation report
          </h3>
          <JsonViewer value={v.validation_report} />
        </section>
      )}
      {select.error && <ErrorState error={select.error} onRetry={() => select.mutate()} />}
      <div className="flex flex-wrap gap-2">
        <Button className="max-md:h-10" disabled={v.status !== "ready" || v.diagnostic || v.is_chat_selected || select.isPending} onClick={() => select.mutate()}>
          Select for chat
        </Button>
        {(v.status === "ready" || v.status === "failed") && (
          <ConfirmDialog
            trigger={
              <Button variant="outline" className="max-md:h-10">
                Purge
              </Button>
            }
            title={`Purge version v${v.revision}?`}
            description="Deletes this variant's Chroma collection. Experiments that need exactly this index can no longer be reproduced; the records stay in the database."
            confirmLabel="Purge"
            confirmDisabled={!acknowledged || typedName !== v.collection_name}
            onConfirm={purge}
          >
            <div className="flex items-center gap-2">
              <input id="purge-ack" type="checkbox" className="size-4 accent-brand max-md:size-5" checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)} />
              <Label htmlFor="purge-ack">I understand this loses reproducibility</Label>
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="purge-name">
                Type <code className="font-mono">{v.collection_name}</code> to confirm
              </Label>
              <Input id="purge-name" value={typedName} onChange={(event) => setTypedName(event.target.value)} autoComplete="off" />
            </div>
          </ConfirmDialog>
        )}
      </div>
    </div>
  );
}
