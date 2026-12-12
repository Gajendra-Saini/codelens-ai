import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, queryRepository, uploadRepository } from "@/lib/api";

describe("api error mapping and history payload", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("maps 503 with backend detail to llm_unavailable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "The generation service is temporarily unavailable (status 503)." }), {
          status: 503,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(queryRepository("repo-1", "test?")).rejects.toMatchObject({
      kind: "llm_unavailable",
      detail: "The generation service is temporarily unavailable (status 503).",
    });
  });

  it("maps network fetch failure to unavailable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(queryRepository("repo-1", "test?")).rejects.toBeInstanceOf(ApiError);
    await expect(queryRepository("repo-1", "test?")).rejects.toMatchObject({
      kind: "unavailable",
    });
  });

  it("sends conversation history in query request body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ answer: "ok", sufficient: true, results: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await queryRepository("repo-1", "Follow up?", [{ question: "First?", answer: "Ans 1" }]);

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(JSON.parse(init.body as string)).toEqual({
      repository_id: "repo-1",
      question: "Follow up?",
      history: [{ question: "First?", answer: "Ans 1" }],
    });
  });

  it("posts uploaded files to /repositories/upload", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ repository_id: "up-1", files_found: 1, results: [], deleted_files: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const res = await uploadRepository("my-docs", [{ path: "notes.md", content: "# Hello" }]);
    expect(res.repository_id).toBe("up-1");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/repositories\/upload$/);
    expect(JSON.parse(init.body as string)).toEqual({
      project_name: "my-docs",
      files: [{ path: "notes.md", content: "# Hello" }],
    });
  });
});
