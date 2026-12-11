"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const MAX_HEIGHT = 240;

export type EditableUserMessageProps = {
  initialText: string;
  onSave: (text: string) => void;
  onCancel: () => void;
};

export function EditableUserMessage({
  initialText,
  onSave,
  onCancel,
}: EditableUserMessageProps) {
  const [value, setValue] = useState(initialText);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const trimmed = value.trim();
  const canSave = trimmed.length > 0 && trimmed !== initialText.trim();

  const resize = useCallback(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "0px";
    element.style.height = `${Math.min(element.scrollHeight, MAX_HEIGHT)}px`;
  }, []);

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    resize();
    element.focus();
    element.setSelectionRange(element.value.length, element.value.length);
  }, [resize]);

  useEffect(() => {
    resize();
  }, [value, resize]);

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      onCancel();
      return;
    }

    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
      event.preventDefault();
      if (canSave) onSave(trimmed);
    }
  }

  return (
    <div className="w-full sm:max-w-[85%]">
      <div className="rounded-2xl border border-border bg-card p-2 focus-within:border-ring/40 focus-within:ring-2 focus-within:ring-ring/25">
        <textarea
          ref={textareaRef}
          rows={1}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={handleKeyDown}
          aria-label="Modifier la question"
          className="max-h-60 min-h-10 w-full resize-none bg-transparent px-2.5 py-2 text-[0.95rem] leading-6 text-foreground outline-none placeholder:text-muted-foreground"
        />
        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <Button
            type="button"
            variant="ghost"
            onClick={onCancel}
            className="h-10 rounded-xl px-3 text-muted-foreground hover:bg-muted hover:text-foreground sm:h-8"
          >
            Annuler
          </Button>
          <Button
            type="button"
            onClick={() => {
              if (canSave) onSave(trimmed);
            }}
            disabled={!canSave}
            className={cn(
              "h-10 rounded-xl bg-foreground px-3 text-background hover:bg-foreground/90 sm:h-8",
            )}
          >
            Enregistrer et renvoyer
          </Button>
        </div>
      </div>
      <p className="mt-1.5 text-right text-[11px] text-muted-foreground">
        Ctrl/⌘ + Entrée pour enregistrer · Échap pour annuler
      </p>
    </div>
  );
}
