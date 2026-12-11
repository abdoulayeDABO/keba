import type { UIMessage } from "ai";

export function getMessageText(message?: UIMessage | null): string {
  if (!message) return "";
  return message.parts
    .filter((part) => part.type === "text")
    .map((part) => part.text)
    .join("");
}

export function getMessageReasoning(message?: UIMessage | null): string {
  if (!message) return "";
  return message.parts
    .filter((part) => part.type === "reasoning")
    .map((part) => part.text)
    .join("\n\n");
}

export function getLastUserMessage(
  messages: UIMessage[],
): UIMessage | undefined {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (messages[index]?.role === "user") {
      return messages[index];
    }
  }
  return undefined;
}

export function getFollowingAssistantId(
  messages: UIMessage[],
  userIndex: number,
): string | undefined {
  const next = messages[userIndex + 1];
  return next?.role === "assistant" ? next.id : undefined;
}
