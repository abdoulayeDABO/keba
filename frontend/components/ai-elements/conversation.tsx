"use client";

import type { ComponentProps } from "react";
import { ArrowDownIcon } from "lucide-react";
import {
  StickToBottom,
  useStickToBottomContext,
} from "use-stick-to-bottom";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type ConversationProps = ComponentProps<typeof StickToBottom>;

export function Conversation({ className, ...props }: ConversationProps) {
  return (
    <StickToBottom
      role="log"
      initial="smooth"
      resize="smooth"
      className={cn("relative flex-1 overflow-y-hidden", className)}
      {...props}
    />
  );
}

export function ConversationContent({
  className,
  ...props
}: ComponentProps<typeof StickToBottom.Content>) {
  return (
    <StickToBottom.Content
      className={cn("flex flex-col gap-8 p-4", className)}
      {...props}
    />
  );
}

export function ConversationScrollButton({
  className,
  ...props
}: ComponentProps<typeof Button>) {
  const { isAtBottom, scrollToBottom } = useStickToBottomContext();

  if (isAtBottom) return null;

  return (
    <Button
      type="button"
      size="icon"
      variant="outline"
      aria-label="Aller au dernier message"
      onClick={() => {
        void scrollToBottom();
      }}
      className={cn(
        "absolute bottom-4 left-1/2 z-10 size-10 -translate-x-1/2 rounded-full bg-background sm:size-8",
        className,
      )}
      {...props}
    >
      <ArrowDownIcon aria-hidden />
    </Button>
  );
}
