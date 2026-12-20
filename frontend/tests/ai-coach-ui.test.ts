import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import { QueryObserver } from "@tanstack/react-query";
import {
  formatAICoachError,
  getAnalyticsEvidenceHref,
  parseSafeMarkdownBlocks,
  SUGGESTED_COACH_QUESTIONS,
} from "@/lib/ai/helpers";
import { ApiError } from "@/lib/api/errors";
import { createQueryClient, queryKeys } from "@/lib/query";
import {
  clearAIConversationMessages,
  createAIConversation,
  deleteAIConversation,
  getAIConversation,
  getAIStatus,
  listAIConversations,
  sendAIConversationMessage,
} from "@/services/ai";

const originalFetch = globalThis.fetch;
const originalEnvBase = process.env.NEXT_PUBLIC_API_BASE_URL;

afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalEnvBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
  else process.env.NEXT_PUBLIC_API_BASE_URL = originalEnvBase;
});

describe("AI Coach services, query keys, safe markdown, and error mapping", () => {
  it("normalizes AI query keys and maps analytics evidence hrefs cleanly", () => {
    assert.deepEqual(queryKeys.ai.conversations("Amit"), [
      "ai",
      "developer",
      "amit",
      "conversations",
    ]);
    assert.deepEqual(queryKeys.ai.conversation("AMIT", "conv-1"), [
      "ai",
      "developer",
      "amit",
      "conversation",
      "conv-1",
    ]);
    assert.equal(getAnalyticsEvidenceHref("intelligence"), "/analytics?tab=intelligence");
    assert.equal(getAnalyticsEvidenceHref("leetcode"), "/analytics?tab=leetcode");
    assert.ok(SUGGESTED_COACH_QUESTIONS.length >= 4);
  });

  it("parses safe markdown blocks without interpreting raw HTML tags", () => {
    const sample = [
      "Your cadence improved over the last 30 days.",
      "",
      "- Active on 18 of 30 days",
      "- Current streak: 6d",
      "",
      "```json",
      '{"active_day_ratio": 0.6}',
      "```",
    ].join("\n");

    const blocks = parseSafeMarkdownBlocks(sample);
    assert.equal(blocks.length, 3);
    assert.equal(blocks[0].type, "paragraph");
    assert.equal(blocks[1].type, "list");
    assert.deepEqual(blocks[1].lines, ["Active on 18 of 30 days", "Current streak: 6d"]);
    assert.equal(blocks[2].type, "code");
    assert.equal(blocks[2].language, "json");
  });

  it("formats 503 disabled, 504 timeout, 429 rate limit, and 502 validation errors safely", () => {
    assert.match(
      formatAICoachError(
        new ApiError({
          message: "AI Coach disabled",
          status: 503,
          category: "unavailable",
          url: "http://localhost:8000/api/v1/ai/chat",
        }),
      ),
      /disabled/i,
    );
    assert.match(
      formatAICoachError(
        new ApiError({
          message: "timeout",
          status: 504,
          category: "unavailable",
          url: "http://localhost:8000/api/v1/ai/chat",
        }),
      ),
      /timed out/i,
    );
    assert.match(
      formatAICoachError(
        new ApiError({
          message: "too many",
          status: 429,
          category: "rate_limit",
          url: "http://localhost:8000/api/v1/ai/chat",
        }),
      ),
      /rate limit/i,
    );
    assert.match(
      formatAICoachError(
        new ApiError({
          message: "bad schema",
          status: 502,
          category: "unavailable",
          url: "http://localhost:8000/api/v1/ai/chat",
        }),
      ),
      /validation/i,
    );
  });

  it("wires all AI Coach conversation lifecycle endpoints cleanly and observes status", async () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://localhost:8000";
    const calls: Array<{ url: string; method: string }> = [];

    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      calls.push({ url, method });
      if (url.endsWith("/api/v1/ai/status")) {
        return new Response(
          JSON.stringify({
            enabled: false,
            provider: "mock",
            model: "gitlee-deterministic-v1",
            available: false,
            detail: "Disabled",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (method === "DELETE" && !url.endsWith("/messages")) {
        return new Response(null, { status: 204 });
      }
      return new Response(JSON.stringify({ id: "conv-1", developer_slug: "amit", messages: [] }), {
        status: method === "POST" && url.endsWith("/conversations") ? 201 : 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    const client = createQueryClient();
    const observer = new QueryObserver(client, {
      queryKey: queryKeys.ai.status(),
      queryFn: ({ signal }) => getAIStatus({ signal }),
    });
    const statusResult = await observer.refetch();
    assert.equal(statusResult.data?.enabled, false);
    observer.destroy();
    client.clear();

    await createAIConversation({ developer_slug: "amit" });
    await listAIConversations("amit");
    await getAIConversation("conv-1", "amit");
    await sendAIConversationMessage("conv-1", { developer_slug: "amit", message: "Summarize" });
    await clearAIConversationMessages("conv-1", "amit");
    await deleteAIConversation("conv-1", "amit");

    assert.equal(calls.length, 7);
    assert.match(calls[1].url, /\/api\/v1\/ai\/conversations$/);
    assert.match(calls[2].url, /developer_slug=amit/);
    assert.match(calls[4].url, /\/api\/v1\/ai\/conversations\/conv-1\/messages$/);
    assert.equal(calls[5].method, "DELETE");
    assert.equal(calls[6].method, "DELETE");
  });
});
