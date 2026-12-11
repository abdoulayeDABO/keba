"use client";

import { useEffect, useRef, useState } from "react";
import type { ChatStatus } from "ai";
import { CopyIcon } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { toast } from "sonner";

import {
  Message,
  MessageAction,
  MessageActions,
  MessageContent,
  MessageResponse,
} from "@/components/ai-elements/message";
import {
  Reasoning,
  ReasoningContent,
  ReasoningTrigger,
} from "@/components/ai-elements/reasoning";
import { EditableUserMessage } from "@/components/chat/editable-user-message";
import { FeedbackActions } from "@/components/chat/feedback-actions";
import { Sources } from "@/components/chat/sources";
import { SuggestionChip } from "@/components/chat/suggestion-chip";
import { ThinkingIndicator } from "@/components/chat/thinking-indicator";
import { UserMessageActions } from "@/components/chat/user-message-actions";
import {
  getFollowingAssistantId,
  getMessageReasoning,
  getMessageText,
} from "@/lib/chat";
import type { LegalChatMessage } from "@/lib/rag";
import { parseSources } from "@/lib/sources";

type MessageListProps = {
  messages: LegalChatMessage[];
  status: ChatStatus;
  suggestions: string[];
  onFollowUp: (question: string) => void;
  onEditMessage: (messageId: string, text: string) => void;
  onRegenerateMessage: (
    text: string,
    userId: string,
    assistantId?: string,
  ) => void;
};

type MessageAnimation = {
  initial: false | { opacity: number; y: number };
  animate: { opacity: number; y: number };
  transition: { duration: number; ease: "easeOut" };
};

function findLastAssistantIndex(messages: LegalChatMessage[]): number {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (messages[index]?.role === "assistant") return index;
  }
  return -1;
}

export function MessageList({
  messages,
  status,
  suggestions,
  onFollowUp,
  onEditMessage,
  onRegenerateMessage,
}: MessageListProps) {
  const shouldReduceMotion = useReducedMotion();
  const [editingId, setEditingId] = useState<string | null>(null);
  const editButtonRefs = useRef(new Map<string, HTMLButtonElement>());

  const busy = status === "submitted" || status === "streaming";
  const lastAssistantIndex = findLastAssistantIndex(messages);
  const lastAssistant =
    lastAssistantIndex >= 0 ? messages[lastAssistantIndex] : undefined;

  const showThinking =
    status === "submitted" ||
    (status === "streaming" &&
      (!lastAssistant ||
        (!getMessageText(lastAssistant).trim() &&
          !getMessageReasoning(lastAssistant).trim())));

  const animation: MessageAnimation = {
    initial: shouldReduceMotion ? false : { opacity: 0, y: 8 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.28, ease: "easeOut" },
  };

  useEffect(() => {
    if (editingId && busy) {
      setEditingId(null);
    }
  }, [busy, editingId]);

  useEffect(() => {
    if (
      editingId &&
      !messages.some(
        (message) => message.id === editingId && message.role === "user",
      )
    ) {
      setEditingId(null);
    }
  }, [editingId, messages]);

  function focusEditButton(id: string) {
    requestAnimationFrame(() => {
      editButtonRefs.current.get(id)?.focus();
    });
  }

  return (
    <div className="flex flex-col gap-8">
      {messages.map((message, index) => {
        if (message.role === "user") {
          const text = getMessageText(message);
          if (!text.trim()) return null;

          const isEditing = editingId === message.id;
          const assistantId = getFollowingAssistantId(messages, index);

          return (
            <motion.div key={message.id} {...animation}>
              <Message from="user">
                <MessageContent className="group/user items-end gap-1.5">
                  {isEditing ? (
                    <EditableUserMessage
                      initialText={text}
                      onSave={(nextText) => {
                        setEditingId(null);
                        onEditMessage(message.id, nextText);
                      }}
                      onCancel={() => {
                        setEditingId(null);
                        focusEditButton(message.id);
                      }}
                    />
                  ) : (
                    <>
                      <div className="max-w-[85%] rounded-2xl bg-foreground px-4 py-2.5 text-[0.95rem] leading-relaxed whitespace-pre-wrap text-background">
                        {text}
                      </div>
                      <UserMessageActions
                        text={text}
                        busy={busy}
                        onEdit={() => setEditingId(message.id)}
                        onRegenerate={() =>
                          onRegenerateMessage(text, message.id, assistantId)
                        }
                        editButtonRef={(element) => {
                          if (element) {
                            editButtonRefs.current.set(message.id, element);
                          } else {
                            editButtonRefs.current.delete(message.id);
                          }
                        }}
                      />
                    </>
                  )}
                </MessageContent>
              </Message>
            </motion.div>
          );
        }

        if (message.role !== "assistant") return null;

        return (
          <AssistantMessage
            key={message.id}
            message={message}
            isStreaming={
              status === "streaming" && index === messages.length - 1
            }
            canShowFollowUps={
              index === lastAssistantIndex &&
              status === "ready" &&
              suggestions.length > 0
            }
            suggestions={suggestions}
            onFollowUp={onFollowUp}
            animation={animation}
          />
        );
      })}

      {showThinking ? (
        <motion.div {...animation}>
          <ThinkingIndicator />
        </motion.div>
      ) : null}
    </div>
  );
}

function AssistantMessage({
  message,
  isStreaming,
  canShowFollowUps,
  suggestions,
  onFollowUp,
  animation,
}: {
  message: LegalChatMessage;
  isStreaming: boolean;
  canShowFollowUps: boolean;
  suggestions: string[];
  onFollowUp: (question: string) => void;
  animation: MessageAnimation;
}) {
  const reasoning = getMessageReasoning(message);
  const { content, sources } = parseSources(getMessageText(message));

  const hasReasoning = reasoning.trim().length > 0;
  const hasText = content.trim().length > 0;
  const hasSources = sources.length > 0;

  if (!hasText && !hasReasoning && !hasSources) return null;

  async function copyAnswer() {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Presse-papiers indisponible");
      }
      await navigator.clipboard.writeText(content.trim());
      toast.success("Réponse copiée");
    } catch {
      toast.error("Copie impossible");
    }
  }

  return (
    <motion.div {...animation}>
      <Message from="assistant">
        <MessageContent className="gap-0">
          {hasReasoning ? (
            <Reasoning
              isStreaming={isStreaming}
              // defaultOpen={isStreaming}
          >
              <ReasoningTrigger />
              <ReasoningContent>{reasoning}</ReasoningContent>
            </Reasoning>
          ) : null}

          {hasText ? (
            <div className="font-serif text-[1.0625rem] leading-8 text-foreground">
              <MessageResponse isAnimating={isStreaming}>
                {content}
              </MessageResponse>
            </div>
          ) : null}

          {hasSources && !isStreaming ? <Sources sources={sources} /> : null}

          {hasText && !isStreaming ? (
            <MessageActions className="mt-2">
              <MessageAction
                label="Copier la réponse"
                title="Copier"
                onClick={copyAnswer}
                className="size-10 text-muted-foreground hover:text-foreground sm:size-8"
              >
                <CopyIcon aria-hidden />
              </MessageAction>
              <FeedbackActions answerId={message.id} />
            </MessageActions>
          ) : null}

          {canShowFollowUps && hasText ? (
            <div className="mt-5">
              <p className="mb-2 font-sans text-[11px] font-medium tracking-[0.08em] text-muted-foreground uppercase">
                Pour aller plus loin
              </p>
              <div className="flex flex-wrap gap-2">
                {suggestions.map((suggestion) => (
                  <SuggestionChip
                    key={suggestion}
                    onClick={() => onFollowUp(suggestion)}
                    className="px-3.5 py-1.5 text-left text-[0.8125rem]"
                  >
                    {suggestion}
                  </SuggestionChip>
                ))}
              </div>
            </div>
          ) : null}
        </MessageContent>
      </Message>
    </motion.div>
  );
}
