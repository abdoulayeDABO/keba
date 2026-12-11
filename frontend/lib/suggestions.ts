export type SuggestionsResponse = {
  suggestions: string[];
};

export async function fetchSuggestions(
  question: string,
  answer: string,
  signal?: AbortSignal,
): Promise<string[]> {
  const response = await fetch("/api/suggestions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, answer }),
    signal,
  });

  if (!response.ok) {
    throw new Error("Suggestions indisponibles");
  }

  const data = (await response.json()) as SuggestionsResponse;
  if (!Array.isArray(data.suggestions)) return [];

  return data.suggestions
    .filter((item): item is string => typeof item === "string")
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 3);
}
