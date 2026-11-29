// Purpose: protects the upload contract (real byte progress, abort, error envelope) and the shared envelope parsing; stubs XMLHttpRequest only.
import { afterEach, describe, expect, test, vi } from "vitest";
import { ApiError, toApiError } from "@/lib/api";
import { MAX_UPLOAD_BYTES, checkFile, documentFileUrl, formatBytes, listDocuments, uploadDocument } from "@/lib/documents";

class FakeXhr {
  static last: FakeXhr;
  upload: { onprogress?: (e: { loaded: number; total: number }) => void; onload?: () => void } = {};
  onload?: () => void;
  onerror?: () => void;
  onabort?: () => void;
  status = 0;
  responseText = "";
  headers: Record<string, string> = {};
  opened: [string, string] | null = null;
  sent: FormData | null = null;
  abort = vi.fn(() => this.onabort?.());
  constructor() {
    FakeXhr.last = this;
  }
  open(method: string, url: string) {
    this.opened = [method, url];
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: FormData) {
    this.sent = body;
  }
  getResponseHeader(name: string) {
    return name === "X-Correlation-ID" ? "server-id" : null;
  }
  respond(status: number, body: unknown) {
    this.status = status;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }
}

function start() {
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  const events: string[] = [];
  const file = new File(["%PDF-"], "a.pdf", { type: "application/pdf" });
  const upload = uploadDocument("kb-1", file, {
    progress: (loaded, total) => events.push(`progress ${loaded}/${total}`),
    sent: () => events.push("sent"),
  });
  return { upload, events, xhr: FakeXhr.last };
}

afterEach(() => vi.unstubAllGlobals());

describe("uploadDocument", () => {
  test("upload_progress_maps_bytes: progress, then sent, then the 201 resolves", async () => {
    const { upload, events, xhr } = start();
    expect(xhr.opened).toEqual(["POST", "/api/v1/knowledge-bases/kb-1/documents"]);
    expect((xhr.sent as FormData).get("file")).toBeInstanceOf(File);
    xhr.upload.onprogress?.({ loaded: 2, total: 5 });
    xhr.upload.onload?.();
    const created = { document: { id: "d1" }, version: { id: "v1" } };
    xhr.respond(201, created);
    await expect(upload.promise).resolves.toEqual(created);
    expect(events).toEqual(["progress 2/5", "sent"]);
  });

  test("upload_abort_rejects_and_calls_xhr_abort", async () => {
    const { upload, xhr } = start();
    upload.abort();
    expect(xhr.abort).toHaveBeenCalledOnce();
    await expect(upload.promise).rejects.toMatchObject({ name: "AbortError" });
  });

  test("upload_error_envelope_becomes_api_error: 409 keeps details.existing_document_id", async () => {
    const { upload, xhr } = start();
    xhr.respond(409, {
      error: {
        code: "duplicate_document",
        message: "This file already exists",
        correlation_id: "c1",
        details: { existing_document_id: "d9" },
      },
    });
    const error = await upload.promise.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, code: "duplicate_document", correlationId: "c1" });
    expect((error as ApiError).details).toEqual({ existing_document_id: "d9" });
  });

  test("a network failure becomes the network_error ApiError", async () => {
    const { upload, xhr } = start();
    xhr.onerror?.();
    await expect(upload.promise).rejects.toMatchObject({ code: "network_error", status: 0 });
  });
});

describe("toApiError", () => {
  test("toApiError_shared_by_apiFetch: falls back to the header id when the envelope has none", () => {
    const error = toApiError(500, { error: { code: "x", message: "m" } }, new Headers({ "X-Correlation-ID": "h" }), "client");
    expect(error).toMatchObject({ code: "x", correlationId: "h" });
  });

  test("a non-envelope body is a bad_gateway", () => {
    expect(toApiError(502, "<html>", new Headers(), "client")).toMatchObject({ code: "bad_gateway", correlationId: "client" });
  });
});

describe("document urls", () => {
  test("documentFileUrl points at the file route", () => {
    expect(documentFileUrl("d1")).toBe("/api/v1/documents/d1/file");
  });

  test("listDocuments drops empty params", () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    void listDocuments("kb-1", { q: "", status: "ready", limit: 50, offset: 0 });
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe("/api/v1/knowledge-bases/kb-1/documents?status=ready&limit=50&offset=0");
  });
});

describe("formatBytes", () => {
  test("picks the unit by magnitude", () => {
    expect([formatBytes(512), formatBytes(2048), formatBytes(5 * 1024 * 1024)]).toEqual(["512 B", "2.0 KB", "5.0 MB"]);
  });
});

describe("checkFile", () => {
  const file = (name: string, size = 10) => new File([new Uint8Array(size)], name);

  test("accepts each supported extension, ignoring case, and names its format", () => {
    expect(["a.PDF", "b.docx", "c.htm", "d.html", "e.txt"].map((n) => checkFile(file(n)))).toEqual([
      { format: "PDF" },
      { format: "DOCX" },
      { format: "HTML" },
      { format: "HTML" },
      { format: "TXT" },
    ]);
  });

  test("rejects an unsupported extension with an inline message", () => {
    expect(checkFile(file("a.png"))).toEqual({ error: "Unsupported file type. Choose a PDF, DOCX, HTML or TXT file." });
  });

  test("rejects a file over the size limit", () => {
    const big = { name: "a.pdf", size: MAX_UPLOAD_BYTES + 1 } as File;
    expect(checkFile(big)).toEqual({ error: expect.stringContaining("larger than") });
  });
});
