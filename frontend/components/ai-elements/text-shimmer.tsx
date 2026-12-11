import type { CSSProperties, ElementType, ReactNode } from "react";

import { cn } from "@/lib/utils";

export type TextShimmerProps = {
  children: ReactNode;
  as?: ElementType;
  className?: string;
  duration?: number;
};

export function TextShimmer({
  children,
  as: Component = "span",
  className,
  duration = 2.5,
}: TextShimmerProps) {
  return (
    <Component
      className={cn("text-shimmer", className)}
      style={{ "--shimmer-duration": `${duration}s` } as CSSProperties}
    >
      {children}
    </Component>
  );
}
