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
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      ...init,
      headers: { Accept: "application/json", "X-Correlation-ID": clientId, ...init?.headers },
    });
  } catch {
    throw new ApiError("Cannot reach the API", 0, "network_error", clientId);
  }

  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new ApiError("The API returned an unreadable response", response.status, "bad_gateway", clientId);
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
