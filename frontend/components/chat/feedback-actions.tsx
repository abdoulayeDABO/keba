"use client";

import { useState } from "react";
import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { toast } from "sonner";

import { MessageAction } from "@/components/ai-elements/message";
import { submitFeedback, type FeedbackRating } from "@/lib/feedback";
import { cn } from "@/lib/utils";

type FeedbackActionsProps = {
  answerId: string;
};

const RATINGS: {
  value: FeedbackRating;
  label: string;
  icon: typeof ThumbsUpIcon;
}[] = [
  { value: "up", label: "Réponse utile", icon: ThumbsUpIcon },
  { value: "down", label: "Réponse inutile", icon: ThumbsDownIcon },
];

export function FeedbackActions({ answerId }: FeedbackActionsProps) {
  const [selected, setSelected] = useState<FeedbackRating | null>(null);
  const [pending, setPending] = useState(false);

  async function handleFeedback(rating: FeedbackRating) {
    if (pending || selected === rating) return;

    setPending(true);
    try {
      await submitFeedback(answerId, rating);
      setSelected(rating);
      toast.success("Merci pour votre avis");
    } catch {
      toast.error("Votre avis n'a pas pu être enregistré");
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      {RATINGS.map(({ value, label, icon: Icon }) => (
        <MessageAction
          key={value}
          label={label}
          title={label}
          aria-pressed={selected === value}
          onClick={() => handleFeedback(value)}
          disabled={pending}
          className={cn(
            "size-10 text-muted-foreground hover:text-foreground sm:size-8",
            selected === value && "text-foreground",
          )}
        >
          <Icon aria-hidden />
        </MessageAction>
      ))}
    </>
  );
}
