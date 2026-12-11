export type FeedbackRating = "up" | "down";

const DEFAULT_API_URL = "http://localhost:8000";

function getApiUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_API_URL).replace(
    /\/+$/,
    "",
  );
}

export async function submitFeedback(
  answerId: string,
  rating: FeedbackRating,
  comment?: string,
): Promise<void> {
  const response = await fetch(`${getApiUrl()}/api/v1/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ answer_id: answerId, rating, comment }),
  });

  if (!response.ok) {
    throw new Error("Envoi de l'avis impossible");
  }
}
