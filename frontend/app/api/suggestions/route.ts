import { generateObject } from "ai";

import { getApiKey } from "@/lib/legal-chat";
import {
  SUGGESTIONS_SYSTEM_PROMPT,
  getSuggestionsModel,
  suggestionRequestSchema,
  suggestionSchema,
} from "@/lib/legal-suggestions";

export const maxDuration = 30;

export async function POST(req: Request) {
  if (!getApiKey()) {
    return Response.json({ suggestions: [] }, { status: 500 });
  }

  try {
    const parsed = suggestionRequestSchema.safeParse(await req.json());

    if (!parsed.success) {
      return Response.json({ suggestions: [] }, { status: 400 });
    }

    const { object } = await generateObject({
      model: getSuggestionsModel(),
      schema: suggestionSchema,
      system: SUGGESTIONS_SYSTEM_PROMPT,
      prompt: `Question:\n${parsed.data.question}\n\nRéponse:\n${parsed.data.answer}`,
      temperature: 0.4,
    });

    return Response.json(object);
  } catch {
    return Response.json({ suggestions: [] }, { status: 500 });
  }
}
