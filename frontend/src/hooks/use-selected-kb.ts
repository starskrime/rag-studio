"use client";

import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { getKb, type ApiError, type Kb } from "@/lib/api";

export type KbStatus = "none" | "loading" | "error" | "found" | "missing";

export function resolveKbStatus(
  kbId: string | null,
  query: { isPending: boolean; error: ApiError | null },
): KbStatus {
  if (!kbId) return "none";
  if (query.error) return query.error.status === 404 ? "missing" : "error";
  return query.isPending ? "loading" : "found";
}

/** The selected knowledge base lives in `?kb=`, so it survives reloads and links. */
export function useSelectedKb() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const kbId = searchParams.get("kb");
  // Resolved by id, never by membership in a list page: a 404 is the only "missing".
  const selected = useQuery<Kb, ApiError>({
    queryKey: ["kb", kbId],
    queryFn: () => getKb(kbId as string),
    enabled: !!kbId,
  });
  const status = resolveKbStatus(kbId, { isPending: selected.isPending, error: selected.error });

  function write(id: string | null) {
    const params = new URLSearchParams(searchParams);
    if (id) params.set("kb", id);
    else params.delete("kb");
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname);
  }

  return {
    kbId,
    kb: selected.data,
    refetch: selected.refetch,
    status,
    select: (id: string) => write(id),
    clear: () => write(null),
  };
}
