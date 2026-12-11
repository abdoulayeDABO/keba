import {
  createUIMessageStream,
  createUIMessageStreamResponse,
  type UIMessage,
} from "ai";

export const maxDuration = 60;

const DEFAULT_API_URL = "http://localhost:8000";
const TEXT_ID = "answer";
const MAX_HISTORY_TURNS = 10;
const MAX_HISTORY_CHARS = 4000;

const REFUSAL_MESSAGE =
  "Je ne dispose pas de sources suffisantes dans le corpus pour répondre de manière fiable. Cette réponse est informative et ne remplace pas un avis juridique.";

const CODE_TITLES: Record<string, string> = {
  COCC: "Code des obligations civiles et commerciales",
  "CODE-DE-LA-FAMILLE": "Code de la famille",
  Code_electoral_partie_legislative: "Code électoral (partie législative)",
  "avant-projet-acte-uniforme-ohada-droit-du-travail":
    "Avant-projet OHADA droit du travail",
  codedutravail: "Code du travail",
  codepenal: "Code pénal",
  cocc: "Code des obligations civiles et commerciales",
  "code-de-la-famille": "Code de la famille",
  "code-electoral": "Code électoral (partie législative)",
  "ohada-droit-du-travail": "Avant-projet OHADA droit du travail",
  "code-du-travail": "Code du travail",
  "code-penal": "Code pénal",
};

interface CitationData {
  index?: number;
  code?: string | null;
  article?: string | null;
  page?: number | null;
}

interface BackendEvent {
  type: string;
  data?: unknown;
}

function backendUrl(): string {
  const raw =
    process.env.API_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    DEFAULT_API_URL;
  return raw.replace(/\/+$/, "");
}

function getMessageText(message: UIMessage): string {
  return message.parts
    .map((part) => (part.type === "text" ? part.text : ""))
    .join("");
}

function stripSources(markdown: string): string {
  return markdown
    .replace(
      /(?:^|\n):::sources\b[^\n]*\n?[\s\S]*?(?:\n[ \t]*:::[ \t]*(?=\r?\n|$)|$)/g,
      "",
    )
    .trim();
}

function buildHistory(messages: UIMessage[], lastUserIndex: number) {
  return messages
    .slice(0, lastUserIndex)
    .filter((message) => message.role === "user" || message.role === "assistant")
    .slice(-MAX_HISTORY_TURNS)
    .map((message) => ({
      role: message.role as "user" | "assistant",
      content: stripSources(getMessageText(message)).slice(0, MAX_HISTORY_CHARS),
    }))
    .filter((turn) => turn.content.length > 0);
}

function formatSourceLine(citation: CitationData): string {
  const code = citation.code?.trim() ?? "";
  const title = CODE_TITLES[code] ?? code ?? "Code";
  const article = citation.article?.trim() ?? "";
  const page = citation.page != null ? String(citation.page) : "";
  return `${title} | ${article} | ${page}`;
}

function formatSources(citations: CitationData[]): string {
  const seen = new Set<string>();
  const lines: string[] = [];

  for (const citation of citations) {
    const line = formatSourceLine(citation);
    if (!line.trim() || seen.has(line)) {
      continue;
    }
    seen.add(line);
    lines.push(line);
  }

  if (lines.length === 0) {
    return "";
  }

  return `\n\n:::sources\n${lines.join("\n")}\n:::\n`;
}

async function* readBackendEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<BackendEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }

      buffer += decoder.decode(value, { stream: true });

      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const raw = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);

        const dataLine = raw
          .split("\n")
          .find((line) => line.startsWith("data:"));

        if (dataLine) {
          const payload = dataLine.slice(5).trim();
          if (payload) {
            try {
              yield JSON.parse(payload) as BackendEvent;
            } catch {
              // Ignore les fragments SSE non JSON.
            }
          }
        }

        boundary = buffer.indexOf("\n\n");
      }
    }
  } finally {
    reader.releaseLock();
  }
}

export async function POST(req: Request) {
  const { messages }: { messages?: UIMessage[] } = await req.json();
  const conversation = Array.isArray(messages) ? messages : [];

  let lastUserIndex = -1;
  for (let index = conversation.length - 1; index >= 0; index -= 1) {
    if (conversation[index]?.role === "user") {
      lastUserIndex = index;
      break;
    }
  }

  const question =
    lastUserIndex >= 0 ? getMessageText(conversation[lastUserIndex]).trim() : "";

  if (!question) {
    return new Response("La question ne peut pas être vide.", {
      status: 400,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  }

  const history = buildHistory(conversation, lastUserIndex);

  const stream = createUIMessageStream({
    originalMessages: conversation,
    onError: () => "Le service juridique est momentanément indisponible.",
    execute: async ({ writer }) => {
      writer.write({ type: "start" });
      writer.write({ type: "start-step" });
      writer.write({ type: "text-start", id: TEXT_ID });

      const citations: CitationData[] = [];
      let aborted = false;

      const writeText = (delta: string) => {
        if (delta) {
          writer.write({ type: "text-delta", id: TEXT_ID, delta });
        }
      };

      try {
        const response = await fetch(`${backendUrl()}/api/v1/query`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
          },
          body: JSON.stringify({ question, history, stream: true }),
          signal: req.signal,
        });

        if (!response.ok || !response.body) {
          writeText(
            response.status === 429
              ? "Trop de requêtes. Merci de réessayer dans un instant."
              : "Le service juridique est momentanément indisponible. Merci de réessayer plus tard.",
          );
          return;
        }

        for await (const event of readBackendEvents(response.body)) {
          if (req.signal.aborted) {
            aborted = true;
            break;
          }

          if (event.type === "token") {
            writeText(typeof event.data === "string" ? event.data : "");
            continue;
          }

          if (event.type === "citation") {
            if (event.data && typeof event.data === "object") {
              citations.push(event.data as CitationData);
            }
            continue;
          }

          if (event.type === "error") {
            const detail = (event.data ?? {}) as {
              code?: string;
              message?: string;
            };

            if (detail.code === "NO_SOURCES") {
              writeText(REFUSAL_MESSAGE);
            } else {
              writer.write({
                type: "error",
                errorText:
                  detail.message ??
                  "Une erreur est survenue pendant la génération.",
              });
            }
            return;
          }

          if (event.type === "done") {
            break;
          }
        }
      } catch (error) {
        if (!aborted && (error as Error)?.name !== "AbortError") {
          writer.write({
            type: "error",
            errorText: "La connexion au service juridique a échoué.",
          });
        }
      } finally {
        if (!aborted) {
          writeText(formatSources(citations));
        }
        writer.write({ type: "text-end", id: TEXT_ID });
        writer.write({ type: "finish-step" });
        writer.write({ type: "finish" });
      }
    },
  });

  return createUIMessageStreamResponse({ stream });
}
