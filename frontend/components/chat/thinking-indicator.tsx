import { TextShimmer } from "@/components/ai-elements/text-shimmer";

export function ThinkingIndicator() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center text-sm text-muted-foreground"
    >
      <TextShimmer duration={2.5}>Réflexion en cours...</TextShimmer>
    </div>
  );
}
