"use client";

import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { listKbs, type ApiError, type Kb, type KbPage } from "@/lib/api";

export const SELECTOR_LIMIT = 200;

export type KbStatus = "none" | "loading" | "error" | "found" | "missing";

export function resolveKbStatus(
  kbId: string | null,
  query: { isPending: boolean; isError: boolean; items: Kb[] | undefined },
): KbStatus {
  if (!kbId) return "none";
  if (query.isError) return "error";
  if (query.isPending || !query.items) return "loading";
  return query.items.some((kb) => kb.id === kbId) ? "found" : "missing";
}

/** The selected knowledge base lives in `?kb=`, so it survives reloads and links. */
export function useSelectedKb() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const kbId = searchParams.get("kb");
  const list = useQuery<KbPage, ApiError>({
    queryKey: ["kbs", "selector"],
    queryFn: () => listKbs({ limit: SELECTOR_LIMIT }),
  });
  const status = resolveKbStatus(kbId, { isPending: list.isPending, isError: list.isError, items: list.data?.items });

  function write(id: string | null) {
    const params = new URLSearchParams(searchParams);
    if (id) params.set("kb", id);
    else params.delete("kb");
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname);
  }

  return {
    kbId,
    kb: list.data?.items.find((kb) => kb.id === kbId),
    list,
    status,
    select: (id: string) => write(id),
    clear: () => write(null),
  };
}
