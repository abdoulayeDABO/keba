"use client";

import type { Ref } from "react";
import { CopyIcon, PencilIcon, RotateCwIcon } from "lucide-react";
import { toast } from "sonner";

import {
  MessageAction,
  MessageActions,
} from "@/components/ai-elements/message";

export type UserMessageActionsProps = {
  text: string;
  busy: boolean;
  onEdit: () => void;
  onRegenerate: () => void;
  editButtonRef?: Ref<HTMLButtonElement>;
};

export function UserMessageActions({
  text,
  busy,
  onEdit,
  onRegenerate,
  editButtonRef,
}: UserMessageActionsProps) {
  async function copyQuestion() {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Presse-papiers indisponible");
      }
      await navigator.clipboard.writeText(text);
      toast.success("Question copiée");
    } catch {
      toast.error("Copie impossible");
    }
  }

  return (
    <MessageActions
      className="justify-end opacity-100 transition-opacity duration-200 sm:opacity-0 sm:group-hover/user:opacity-100 sm:group-focus-within/user:opacity-100"
      aria-label="Actions du message"
    >
      <MessageAction
        label="Copier la question"
        title="Copier"
        onClick={copyQuestion}
        disabled={busy}
        className="size-10 text-muted-foreground hover:text-foreground sm:size-8"
      >
        <CopyIcon aria-hidden />
      </MessageAction>
      <MessageAction
        ref={editButtonRef}
        label="Modifier la question"
        title="Modifier"
        onClick={onEdit}
        disabled={busy}
        className="size-10 text-muted-foreground hover:text-foreground sm:size-8"
      >
        <PencilIcon aria-hidden />
      </MessageAction>
      <MessageAction
        label="Relancer la réponse"
        title="Relancer"
        onClick={onRegenerate}
        disabled={busy}
        className="size-10 text-muted-foreground hover:text-foreground sm:size-8"
      >
        <RotateCwIcon aria-hidden />
      </MessageAction>
    </MessageActions>
  );
}
