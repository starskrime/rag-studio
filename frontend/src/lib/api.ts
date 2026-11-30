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

/** JSON from a response body, or undefined when it is not JSON. */
export function parseJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

/** The one place an HTTP failure becomes an ApiError; `body` is undefined when the response was not JSON. */
export function toApiError(
  status: number,
  body: unknown,
  headers: Pick<Headers, "get">,
  clientId: string,
): ApiError {
  if (body === undefined) {
    return new ApiError("The API is not responding properly; check that the stack is running", status, "bad_gateway", clientId);
  }
  if (!isEnvelope(body)) {
    return new ApiError("The API returned an unexpected response", status, "bad_gateway", clientId);
  }
  const { code, message, correlation_id, details } = body.error;
  return new ApiError(message, status, code, correlation_id ?? headers.get("X-Correlation-ID") ?? clientId, details);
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

  const body = parseJson(await response.text());
  if (body === undefined) throw toApiError(response.status, undefined, response.headers, clientId);

  if (response.ok || opts?.acceptStatus?.includes(response.status)) return body as T;
  throw toApiError(response.status, body, response.headers, clientId);
}

export type Ready = {
  status: "ok" | "degraded";
  checks: Record<string, { ok: boolean; detail?: string | null }>;
};

// /ready answers 503 with a full body when degraded; that body is data, not an error.
export const getReady = () => apiFetch<Ready>("/ready", undefined, { acceptStatus: [503] });

export type Kb = {
  id: string;
  name: string;
  description: string | null;
  document_count: number;
  created_at: string;
  updated_at: string;
};
export type KbPage = { items: Kb[]; total: number; limit: number; offset: number };

export const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** Query string from params, skipping unset and empty values. */
export function toQuery(params: Record<string, string | number | undefined>) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") query.set(key, String(value));
  }
  return query.toString();
}

export const listKbs = (params: { q?: string; limit?: number; offset?: number }) =>
  apiFetch<KbPage>(`/knowledge-bases?${toQuery(params)}`);

export const getKb = (id: string) => apiFetch<Kb>(`/knowledge-bases/${encodeURIComponent(id)}`);

export const createKb = (body: { name: string; description?: string | null }) =>
  apiFetch<Kb>("/knowledge-bases", json("POST", body));

export const updateKb = (id: string, body: Partial<{ name: string; description: string | null }>) =>
  apiFetch<Kb>(`/knowledge-bases/${id}`, json("PATCH", body));

export const deleteKb = (id: string) => apiFetch<void>(`/knowledge-bases/${id}`, { method: "DELETE" });
