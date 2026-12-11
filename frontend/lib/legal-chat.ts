import { createGoogleGenerativeAI } from "@ai-sdk/google";

export const DEFAULT_CHAT_MODEL = "gemini-3.5-flash";

export function getApiKey(): string | undefined {
  return (
    process.env.GOOGLE_GENERATIVE_AI_API_KEY?.trim() ||
    process.env.GEMINI_API_KEY?.trim() ||
    undefined
  );
}

export function getChatModelId(): string {
  return process.env.CHAT_MODEL?.trim() || DEFAULT_CHAT_MODEL;
}

export function getGoogleProvider() {
  const apiKey = getApiKey();

  if (!apiKey) {
    throw new Error(
      "Clé API manquante. Ajoutez GOOGLE_GENERATIVE_AI_API_KEY dans frontend/.env.local.",
    );
  }

  return createGoogleGenerativeAI({ apiKey });
}
