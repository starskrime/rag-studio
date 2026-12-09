"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlugZap, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { type EmbeddingConnection, connectionsKey, deleteConnection, listConnections, testConnection } from "@/lib/embeddings";
import { AddConnectionDialog } from "./add-connection-dialog";
import { ErrorLine } from "./add-model-dialog";

function ConnectionRow({ connection }: { connection: EmbeddingConnection }) {
  const queryClient = useQueryClient();
  const test = useMutation<{ dimensions: number }, ApiError, void>({ mutationFn: () => testConnection(connection.name) });

  return (
    <li className="flex flex-col gap-2 rounded-lg border border-line bg-card px-3 py-2.5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 truncate font-medium text-fg">{connection.name}</span>
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={test.isPending} onClick={() => test.mutate()}>
          <PlugZap aria-hidden="true" />
          {test.isPending ? "Testing..." : "Test connection"}
        </Button>
        <ConfirmDialog
          title={`Delete ${connection.name}?`}
          description="Removes the saved URL, model name and key. An index that uses this connection blocks the delete."
          confirmLabel="Delete"
          trigger={
            <Button variant="ghost" size="icon-sm" aria-label={`Delete ${connection.name}`}>
              <Trash2 aria-hidden="true" />
            </Button>
          }
          onConfirm={async () => {
            await deleteConnection(connection.name);
            await queryClient.invalidateQueries({ queryKey: connectionsKey });
          }}
        />
      </div>
      <p className="text-meta text-fg-muted">
        <span className="font-mono">{connection.model}</span> at <span className="break-all font-mono">{connection.base_url}</span> · {connection.dimensions} dimensions ·{" "}
        {connection.key_set ? "Key set" : "No key"}
      </p>
      <p className="text-meta text-fg-2">
        {connection.variants.length === 0 ? "Not used by any index" : `Used by ${connection.variants.map((v) => `${v.knowledge_base} r${v.revision}`).join(", ")}`}
      </p>
      {test.data && (
        <p role="status" className="text-meta text-fg-2">
          Answers with {test.data.dimensions} dimensions.
        </p>
      )}
      <ErrorLine error={test.error} />
    </li>
  );
}

/** Embedding servers hosted elsewhere, reached through an OpenAI-compatible API. */
export function Connections() {
  const [adding, setAdding] = useState(false);
  const connections = useQuery<EmbeddingConnection[], ApiError>({ queryKey: connectionsKey, queryFn: listConnections });
  const addButton = (
    <Button size="sm" className="max-md:h-10" onClick={() => setAdding(true)}>
      <Plus aria-hidden="true" />
      Add connection
    </Button>
  );

  return (
    <section aria-labelledby="connections-heading" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <div className="min-w-0 flex-1">
          <h2 id="connections-heading" className="text-lg font-semibold">
            Connections
          </h2>
          <p className="text-meta text-fg-muted">Embedding servers you host elsewhere, reached through an OpenAI-compatible API.</p>
        </div>
        {addButton}
      </div>
      {connections.error ? (
        <ErrorState error={connections.error} onRetry={() => void connections.refetch()} />
      ) : !connections.data ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          {[0, 1].map((i) => (
            <Skeleton key={i} className="h-11" />
          ))}
        </div>
      ) : connections.data.length === 0 ? (
        <EmptyState title="No connections yet" description="Connect a server such as vLLM, llama.cpp or Ollama by its URL, model name and key." action={addButton} />
      ) : (
        <ul className="flex flex-col gap-2">
          {connections.data.map((connection) => (
            <ConnectionRow key={connection.name} connection={connection} />
          ))}
        </ul>
      )}
      {adding && <AddConnectionDialog onClose={() => setAdding(false)} />}
    </section>
  );
}
