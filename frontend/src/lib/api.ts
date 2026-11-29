export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly correlationId: string,
    readonly details: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Envelope = { error: { code: string; message: string; correlation_id?: string; details?: unknown } };

function isEnvelope(body: unknown): body is Envelope {
  const error = (body as Envelope | null)?.error;
  return typeof error?.code === "string" && typeof error.message === "string";
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit,
  opts?: { acceptStatus?: number[] },
): Promise<T> {
  const clientId = crypto.randomUUID();
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Correlation-ID", clientId);
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, { ...init, headers });
  } catch {
    throw new ApiError("Cannot reach the API", 0, "network_error", clientId);
  }

  if (response.status === 204) return undefined as T;

  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new ApiError("The API is not responding properly; check that the stack is running", response.status, "bad_gateway", clientId);
  }

  if (response.ok || opts?.acceptStatus?.includes(response.status)) return body as T;
  if (!isEnvelope(body)) {
    throw new ApiError("The API returned an unexpected response", response.status, "bad_gateway", clientId);
  }
  const { code, message, correlation_id, details } = body.error;
  throw new ApiError(
    message,
    response.status,
    code,
    correlation_id ?? response.headers.get("X-Correlation-ID") ?? clientId,
    details,
  );
}

export type Ready = {
  status: "ok" | "degraded";
  checks: Record<string, { ok: boolean; detail?: string | null }>;
};

// /ready answers 503 with a full body when degraded; that body is data, not an error.
export const getReady = () => apiFetch<Ready>("/ready", undefined, { acceptStatus: [503] });

export type Kb = { id: string; name: string; description: string | null; created_at: string; updated_at: string };
export type KbPage = { items: Kb[]; total: number; limit: number; offset: number };

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function listKbs(params: { q?: string; limit?: number; offset?: number }) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") query.set(key, String(value));
  }
  return apiFetch<KbPage>(`/knowledge-bases?${query}`);
}

export const getKb = (id: string) => apiFetch<Kb>(`/knowledge-bases/${encodeURIComponent(id)}`);

export const createKb = (body: { name: string; description?: string | null }) =>
  apiFetch<Kb>("/knowledge-bases", json("POST", body));

export const updateKb = (id: string, body: Partial<{ name: string; description: string | null }>) =>
  apiFetch<Kb>(`/knowledge-bases/${id}`, json("PATCH", body));

export const deleteKb = (id: string) => apiFetch<void>(`/knowledge-bases/${id}`, { method: "DELETE" });
