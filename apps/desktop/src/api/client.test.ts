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
});
