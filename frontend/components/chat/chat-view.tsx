"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useChat } from "@ai-sdk/react";
import { toast } from "sonner";

import {
  Conversation,
  ConversationContent,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation";
import { ChatInput } from "@/components/chat/chat-input";
import { MessageList } from "@/components/chat/message-list";
import { SuggestionChip } from "@/components/chat/suggestion-chip";
import { ThemeToggle } from "@/components/chat/theme-toggle";
import { getLastUserMessage, getMessageText } from "@/lib/chat";
import type { LegalChatMessage } from "@/lib/rag";
import { parseSources } from "@/lib/sources";
import { fetchSuggestions } from "@/lib/suggestions";
import { cn } from "@/lib/utils";

const EMPTY_SUGGESTIONS = [
  "Résumer ce contrat",
  "Délais de préavis d'un CDI",
  "Clauses à vérifier dans un bail",
];

function describeError(error: Error): string {
  const message = error.message?.trim();

  if (!message || /fetch|network|load failed/i.test(message)) {
    return "Vérifiez votre connexion puis réessayez.";
  }

  return message;
}

export function ChatView() {
  const [input, setInput] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const stoppedRef = useRef(false);
  const suggestionRequestRef = useRef(0);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const pendingComposerFocus = useRef(false);

  const { messages, sendMessage, status, stop, regenerate } =
    useChat<LegalChatMessage>({
      onError: (error) => {
        if (error.name === "AbortError") return;

        toast.error("Une erreur est survenue", {
          description: describeError(error),
          action: {
            label: "Réessayer",
            onClick: () => {
              stoppedRef.current = false;
              suggestionRequestRef.current += 1;
              setSuggestions([]);
              void regenerate().catch(() => undefined);
            },
          },
        });
      },
      onFinish: ({
        message,
        messages: allMessages,
        isAbort,
        isError,
        isDisconnect,
      }) => {
        if (isAbort || isError || isDisconnect || stoppedRef.current) return;

        const answer = parseSources(getMessageText(message)).content;
        const question = getMessageText(
          getLastUserMessage(allMessages),
        ).trim();

        if (!answer.trim() || !question) return;

        const requestId = ++suggestionRequestRef.current;

        void fetchSuggestions(question, answer)
          .then((next) => {
            if (suggestionRequestRef.current === requestId) {
              setSuggestions(next);
            }
          })
          .catch(() => {
            if (suggestionRequestRef.current === requestId) {
              setSuggestions([]);
            }
          });
      },
    });

  const busy = status === "submitted" || status === "streaming";

  useEffect(() => {
    if (status === "ready" && pendingComposerFocus.current) {
      pendingComposerFocus.current = false;
      requestAnimationFrame(() => composerRef.current?.focus());
    }
  }, [status]);

  const handleSend = useCallback(
    (raw: string) => {
      const text = raw.trim();
      if (!text) return;
      if (status === "submitted" || status === "streaming") return;

      setInput("");
      setSuggestions([]);
      suggestionRequestRef.current += 1;
      stoppedRef.current = false;
      void sendMessage({ text }).catch(() => undefined);
    },
    [sendMessage, status],
  );

  const handleStop = useCallback(() => {
    stop();
    stoppedRef.current = true;
    suggestionRequestRef.current += 1;
    setSuggestions([]);
    pendingComposerFocus.current = true;
    toast("Génération interrompue");
  }, [stop]);

  const handleEditMessage = useCallback(
    (messageId: string, raw: string) => {
      const text = raw.trim();
      if (!text) return;

      setSuggestions([]);
      suggestionRequestRef.current += 1;
      stoppedRef.current = false;
      pendingComposerFocus.current = true;
      toast("Question modifiée, nouvelle réponse en cours");
      void sendMessage({ text, messageId }).catch(() => undefined);
    },
    [sendMessage],
  );

  const handleRegenerateMessage = useCallback(
    (text: string, userId: string, assistantId?: string) => {
      setSuggestions([]);
      suggestionRequestRef.current += 1;
      stoppedRef.current = false;

      toast("Nouvelle réponse en cours");

      const request = assistantId
        ? regenerate({ messageId: assistantId })
        : sendMessage({ text, messageId: userId });

      void request.catch(() => undefined);
    },
    [regenerate, sendMessage],
  );

  const isEmpty = messages.length === 0;

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-background text-foreground">
      <header className="flex shrink-0">
        <div className="mx-auto flex h-14 w-full max-w-3xl items-center justify-between px-4">
          <Link
            href="/"
            aria-label="Keba, accueil"
            className="flex items-center gap-2.5 rounded-lg focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            <Image
              src="/images/keba-mark.svg"
              alt=""
              width={28}
              height={30}
              priority
              unoptimized
              className="h-7 w-auto"
            />
            <span className="text-sm font-semibold tracking-tight">Keba</span>
            <span className="hidden text-xs text-muted-foreground sm:inline">
              Assistant juridique
            </span>
          </Link>
          <ThemeToggle />
        </div>
      </header>

      <Conversation
        className="flex-1"
        aria-live="polite"
        aria-label="Conversation"
      >
        <ConversationContent
          className={cn(
            "mx-auto w-full max-w-3xl px-4 py-8 sm:py-10",
            isEmpty && "min-h-[calc(100dvh-12rem)] justify-center",
          )}
        >
          {isEmpty ? (
            <EmptyState onSelect={handleSend} />
          ) : (
            <MessageList
              messages={messages}
              status={status}
              suggestions={suggestions}
              onFollowUp={handleSend}
              onEditMessage={handleEditMessage}
              onRegenerateMessage={handleRegenerateMessage}
            />
          )}
        </ConversationContent>
        <ConversationScrollButton />
      </Conversation>

      <footer className="shrink-0 bg-background">
        <div className="mx-auto w-full max-w-3xl px-4 pt-3 pb-4">
          <ChatInput
            value={input}
            onChange={setInput}
            onSubmit={() => handleSend(input)}
            onStop={handleStop}
            status={status}
            textareaRef={composerRef}
          />
          <p className="mt-2.5 text-center text-[11px] leading-4 text-muted-foreground">
            Cet assistant fournit des informations générales et ne remplace pas
            un avocat.
          </p>
        </div>
      </footer>
    </div>
  );
}

function EmptyState({ onSelect }: { onSelect: (value: string) => void }) {
  return (
    <section className="mx-auto flex max-w-xl flex-col items-center text-center">
      <Image
        src="/images/keba-mark.svg"
        alt=""
        width={48}
        height={51}
        unoptimized
        className="mb-5 h-12 w-auto"
      />
      <h1 className="text-balance font-serif text-3xl tracking-tight sm:text-4xl">
        Assistant juridique
      </h1>
      <p className="mt-3 max-w-md text-sm leading-6 text-muted-foreground">
        Posez votre question juridique. Les réponses sont sourcées et restent
        des informations générales.
      </p>
      <div className="mt-8 flex flex-wrap justify-center gap-2">
        {EMPTY_SUGGESTIONS.map((suggestion) => (
          <SuggestionChip
            key={suggestion}
            onClick={() => onSelect(suggestion)}
          >
            {suggestion}
          </SuggestionChip>
        ))}
      </div>
    </section>
  );
}
