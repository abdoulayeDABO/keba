import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { submitFeedback } from "./feedback";

const originalFetch = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = originalFetch;
});

function captureFetch(): { url: string; init: RequestInit | undefined }[] {
  const calls: { url: string; init: RequestInit | undefined }[] = [];

  globalThis.fetch = (async (
    input: string | URL | Request,
    init?: RequestInit,
  ) => {
    calls.push({ url: String(input), init });
    return new Response("{}", { status: 201 });
  }) as typeof fetch;

  return calls;
}

test("submitFeedback envoie une note au backend", async () => {
  process.env.NEXT_PUBLIC_API_URL = "http://api.test/";
  const calls = captureFetch();

  await submitFeedback("answer-42", "up", "clair");

  assert.equal(calls.length, 1);
  assert.equal(calls[0]?.url, "http://api.test/api/v1/feedback");
  assert.equal(calls[0]?.init?.method, "POST");
  assert.deepEqual(JSON.parse(String(calls[0]?.init?.body)), {
    answer_id: "answer-42",
    rating: "up",
    comment: "clair",
  });
});

test("submitFeedback rejette une réponse en erreur", async () => {
  process.env.NEXT_PUBLIC_API_URL = "http://api.test";
  globalThis.fetch = (async () =>
    new Response("nope", { status: 500 })) as typeof fetch;

  await assert.rejects(() => submitFeedback("answer-1", "down"));
});
