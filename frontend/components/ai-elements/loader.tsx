"use client";

import { Loader2Icon } from "lucide-react";

import { cn } from "@/lib/utils";

export type LoaderProps = {
  label?: string;
  className?: string;
};

export function Loader({ label = "Chargement", className }: LoaderProps) {
  return (
    <span
      role="status"
      aria-live="polite"
      className={cn("inline-flex items-center justify-center", className)}
    >
      <Loader2Icon className="size-4 animate-spin" aria-hidden />
      <span className="sr-only">{label}</span>
    </span>
  );
}
