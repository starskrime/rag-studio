// Purpose: protects AC 9 (error envelope + correlation id handling) and the /ready 503-as-data contract with T01; stubs global fetch only.
import { afterEach, describe, expect, test, vi } from "vitest";
import { ApiError, apiFetch, createKb, deleteKb, getReady, listKbs } from "@/lib/api";

function stubFetch(response: Response | Error) {
  const fetchMock = vi.fn(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

// Headers the client sent on the first fetch call.
const sentUrl = (fetchMock: ReturnType<typeof stubFetch>, call = 0) =>
  (fetchMock.mock.calls[call] as unknown as [string])[0];

const sentHeaders = (fetchMock: ReturnType<typeof stubFetch>) =>
  new Headers((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].headers);

const envelope = (details: unknown = null) => ({
  error: { code: "not_found", message: "No such thing", correlation_id: "server-id", details },
});

const json = (body: unknown, status: number, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

async function caught(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.then(
    () => null,
    (e: unknown) => e,
  );
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

afterEach(() => vi.unstubAllGlobals());

describe("apiFetch", () => {
  test("maps an envelope error to ApiError with the server correlation id", async () => {
    stubFetch(json(envelope(), 404, { "X-Correlation-ID": "header-id" }));
    const error = await caught(apiFetch("/x"));
    expect(error).toMatchObject({ status: 404, code: "not_found", message: "No such thing", correlationId: "server-id" });
  });

  test("falls back to the response header then the client id", async () => {
    const noId = { error: { code: "boom", message: "Boom", details: null } };
    stubFetch(json(noId, 500, { "X-Correlation-ID": "header-id" }));
    expect((await caught(apiFetch("/x"))).correlationId).toBe("header-id");

    const fetchMock = stubFetch(json(noId, 500));
    const error = await caught(apiFetch("/x"));
    expect(error.correlationId).toBe(sentHeaders(fetchMock).get("X-Correlation-ID"));
  });

  test("passes validation details through untouched", async () => {
    const details = [{ path: "body.name", message: "Field required", code: "missing" }];
    stubFetch(json(envelope(details), 422));
    expect((await caught(apiFetch("/x"))).details).toEqual(details);
  });

  test("non-JSON 502 becomes bad_gateway with the client id", async () => {
    const fetchMock = stubFetch(new Response("<html>Bad Gateway</html>", { status: 502 }));
    const error = await caught(apiFetch("/x"));
    expect(error).toMatchObject({ status: 502, code: "bad_gateway", correlationId: sentHeaders(fetchMock).get("X-Correlation-ID") });
  });

  test("rejected fetch becomes network_error", async () => {
    stubFetch(new TypeError("Failed to fetch"));
    expect(await caught(apiFetch("/x"))).toMatchObject({ code: "network_error", status: 0 });
  });

  test("acceptStatus does not accept other statuses", async () => {
    stubFetch(json({ status: "degraded", checks: {} }, 503));
    expect((await caught(apiFetch("/ready"))).status).toBe(503);
  });

  test("request carries Accept and X-Correlation-ID", async () => {
    const fetchMock = stubFetch(json({ ok: true }, 200));
    await apiFetch("/things");
    expect(fetchMock.mock.calls[0]).toContain("/api/v1/things");
    const headers = sentHeaders(fetchMock);
    expect(headers.get("Accept")).toBe("application/json");
    expect(headers.get("X-Correlation-ID")).toBeTruthy();
  });

  test("keeps caller headers, including a Headers instance, and returns undefined for 204", async () => {
    const fetchMock = stubFetch(new Response(null, { status: 204 }));
    expect(await apiFetch("/x", { method: "DELETE", headers: new Headers({ "X-Custom": "1" }) })).toBeUndefined();
    expect(sentHeaders(fetchMock).get("X-Custom")).toBe("1");
  });
});

describe("getReady", () => {
  test("getReady returns the body of a 503 as data", async () => {
    const body = { status: "degraded", checks: { redis: { ok: false, detail: "down" } } };
    stubFetch(json(body, 503));
    expect(await getReady()).toEqual(body);
  });
});

describe("knowledge base client", () => {
  test("listKbs builds the query string and omits empty params", async () => {
    const page = { items: [], total: 0, limit: 50, offset: 0 };
    const fetchMock = stubFetch(json(page, 200));
    await listKbs({ q: "", limit: 50, offset: 0 });
    expect(sentUrl(fetchMock)).toBe("/api/v1/knowledge-bases?limit=50&offset=0");
    const second = stubFetch(json(page, 200));
    await listKbs({ q: "a b" });
    expect(sentUrl(second)).toBe("/api/v1/knowledge-bases?q=a+b");
  });

  test("deleteKb resolves on 204", async () => {
    const fetchMock = stubFetch(new Response(null, { status: 204 }));
    await expect(deleteKb("k1")).resolves.toBeUndefined();
    expect(fetchMock.mock.calls[0]).toContain("/api/v1/knowledge-bases/k1");
  });

  test("createKb surfaces the 409 envelope as ApiError with code knowledge_base_name_taken", async () => {
    const taken = { error: { code: "knowledge_base_name_taken", message: "taken", correlation_id: "c", details: null } };
    stubFetch(json(taken, 409));
    expect(await caught(createKb({ name: "A" }))).toMatchObject({ status: 409, code: "knowledge_base_name_taken" });
  });
});
