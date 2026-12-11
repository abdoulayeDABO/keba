import { z } from "zod";

import { getChatModelId, getGoogleProvider } from "./legal-chat";

export const suggestionRequestSchema = z.object({
  question: z.string().min(1).max(4000),
  answer: z.string().min(1).max(24000),
});

export const suggestionSchema = z.object({
  suggestions: z.array(z.string().min(1).max(160)).length(3),
});

export const SUGGESTIONS_SYSTEM_PROMPT = `Tu proposes des questions de suivi pour un assistant juridique francophone.
À partir de la question et de la réponse fournies, écris exactement 3 questions de suivi courtes, concrètes et utiles.
Contraintes: en français, 12 mots maximum par question, pas de numérotation, pas de guillemets, pas de point d'interrogation manquant.`;

export function getSuggestionsModel() {
  return getGoogleProvider()(getChatModelId());
}
