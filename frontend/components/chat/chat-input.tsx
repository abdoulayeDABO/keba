"use client";

import {
  useCallback,
  useEffect,
  useRef,
  type FormEvent,
  type KeyboardEvent,
  type RefObject,
} from "react";
import type { ChatStatus } from "ai";

import {
  PromptInput,
  PromptInputSubmit,
  PromptInputTextarea,
} from "@/components/ai-elements/prompt-input";

export type ChatInputProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  status: ChatStatus;
  textareaRef?: RefObject<HTMLTextAreaElement | null>;
};

const MAX_HEIGHT = 192;

export function ChatInput({
  value,
  onChange,
  onSubmit,
  onStop,
  status,
  textareaRef,
}: ChatInputProps) {
  const localRef = useRef<HTMLTextAreaElement>(null);
  const ref = textareaRef ?? localRef;
  const busy = status === "submitted" || status === "streaming";

  const resize = useCallback(() => {
    const element = ref.current;
    if (!element) return;
    element.style.height = "0px";
    element.style.height = `${Math.min(element.scrollHeight, MAX_HEIGHT)}px`;
  }, [ref]);

  useEffect(() => {
    resize();
  }, [value, resize]);

  useEffect(() => {
    if (!busy) return;

    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onStop();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [busy, onStop]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) {
      onStop();
      return;
    }
    if (!value.trim()) return;
    onSubmit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  return (
    <PromptInput onSubmit={handleSubmit} aria-label="Poser une question">
      <PromptInputTextarea
        ref={ref}
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
          resize();
        }}
        onKeyDown={handleKeyDown}
        placeholder="Posez votre question juridique…"
        aria-label="Votre question juridique"
        aria-describedby="composer-help"
        disabled={busy}
        enterKeyHint="send"
      />
      <PromptInputSubmit
        status={status}
        disabled={!busy && !value.trim()}
      />
      <p id="composer-help" className="sr-only">
        Entrée pour envoyer, Maj+Entrée pour un saut de ligne. Échap pour
        arrêter la génération.
      </p>
    </PromptInput>
  );
}
