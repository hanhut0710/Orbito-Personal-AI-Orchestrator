import { afterEach, describe, expect, it, vi } from "vitest";

import { OrbitoApiClient, OrbitoApiError } from "./client";

describe("OrbitoApiClient", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("attaches Bearer token header on requests", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ok", service: "orbito-backend", version: "0.1.0" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const client = new OrbitoApiClient("http://127.0.0.1:8765/", "secret-token-123");
    const res = await client.health();

    expect(res.status).toBe("ok");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("http://127.0.0.1:8765/api/v1/health");
    const headers = new Headers(init?.headers);
    expect(headers.get("Authorization")).toBe("Bearer secret-token-123");
  });

  it("throws structured OrbitoApiError for 409 task_blocks_dependents", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          code: "task_blocks_dependents",
          message: "Task blocks unfinished tasks.",
          details: {
            dependent_tasks: [{ id: "t-2", title: "Deploy app", status: "todo" }],
          },
        }),
        { status: 409, headers: { "Content-Type": "application/json" } },
      ),
    );

    const client = new OrbitoApiClient("http://127.0.0.1:8765", null);
    await expect(client.archiveTask("t-1", false)).rejects.toSatisfy((err: unknown) => {
      return (
        err instanceof OrbitoApiError &&
        err.status === 409 &&
        err.code === "task_blocks_dependents" &&
        Array.isArray(err.details.dependent_tasks)
      );
    });
  });

  it("streams typed SSE events via fetch() with Bearer token", async () => {
    const ssePayload =
      'event: status_changed\ndata: {"status":"running"}\n\n' +
      'event: approval_required\ndata: {"proposal_group_id":"grp-1"}\n\n';
    const encoder = new TextEncoder();
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(encoder.encode(ssePayload));
        controller.close();
      },
    });
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    );

    const client = new OrbitoApiClient("http://127.0.0.1:8765", "sse-token-999");
    const received: Array<{ event: string; data: Record<string, unknown> }> = [];
    await client.streamAgentRunEvents("run-1", (evt) => received.push(evt));

    expect(received).toEqual([
      { event: "status_changed", data: { status: "running" } },
      { event: "approval_required", data: { proposal_group_id: "grp-1" } },
    ]);
    const [, init] = fetchMock.mock.calls[0]!;
    expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer sse-token-999");
  });

  it("calls Gemini API key endpoints and /api/v1/agent/llm/health", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: 1,
            llm_base_url: "https://generativelanguage.googleapis.com/v1beta",
            llm_model: "gemini-3.5-flash-lite",
            llm_api_key_configured: true,
            llm_api_key_masked: "AIza...7x9Q",
            timezone: "UTC",
            work_day_start: "09:00",
            work_day_end: "18:00",
            default_approval_mode: "always_ask",
            updated_at: "2026-12-14T01:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            online: true,
            provider: "gemini",
            base_url: "https://generativelanguage.googleapis.com/v1beta",
            configured_model: "gemini-3.5-flash-lite",
            api_key_configured: true,
            model_available: true,
            available_models: ["gemini-3.5-flash-lite"],
            error: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    const client = new OrbitoApiClient("http://127.0.0.1:8765", "tok-1");
    const prefs = await client.setLlmApiKey("AIzaSySample7x9Q");
    expect(prefs.llm_api_key_configured).toBe(true);
    expect(prefs.llm_api_key_masked).toBe("AIza...7x9Q");

    const health = await client.getLlmHealth();
    expect(health.online).toBe(true);
    expect(health.provider).toBe("gemini");

    expect(fetchMock.mock.calls[0]![0]).toBe(
      "http://127.0.0.1:8765/api/v1/preferences/llm-api-key",
    );
    expect(fetchMock.mock.calls[0]![1]?.method).toBe("PUT");
    expect(fetchMock.mock.calls[1]![0]).toBe("http://127.0.0.1:8765/api/v1/agent/llm/health");
  });
});
