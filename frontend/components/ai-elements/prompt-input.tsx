"use client";

import { forwardRef, type ComponentProps } from "react";
import type { ChatStatus } from "ai";
import { ArrowUpIcon, SquareIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function PromptInput({
  className,
  ...props
}: ComponentProps<"form">) {
  return (
    <form
      className={cn(
        "flex w-full items-end gap-2 rounded-2xl border border-border bg-card p-2 transition-colors focus-within:border-ring/40 focus-within:ring-2 focus-within:ring-ring/25",
        className,
      )}
      {...props}
    />
  );
}

export const PromptInputTextarea = forwardRef<
  HTMLTextAreaElement,
  ComponentProps<"textarea">
>(function PromptInputTextarea({ className, ...props }, ref) {
  return (
    <textarea
      ref={ref}
      rows={1}
      className={cn(
        "max-h-48 min-h-10 flex-1 resize-none bg-transparent px-3 py-2.5 text-[0.95rem] leading-6 text-foreground outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-60",
        className,
      )}
      {...props}
    />
  );
});

export type PromptInputSubmitProps = ComponentProps<typeof Button> & {
  status: ChatStatus;
};

export function PromptInputSubmit({
  status,
  className,
  ...props
}: PromptInputSubmitProps) {
  const busy = status === "submitted" || status === "streaming";

  return (
    <Button
      type="submit"
      size="icon"
      aria-label={busy ? "Arrêter la génération" : "Envoyer la question"}
      title={busy ? "Arrêter" : "Envoyer"}
      className={cn(
        "size-11 shrink-0 rounded-full bg-primary text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:ring-2 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-40",
        className,
      )}
    >
      {busy ? (
        <SquareIcon className="size-3.5 fill-current" aria-hidden />
      ) : (
        <ArrowUpIcon aria-hidden />
      )}
    </Button>
  );
}
