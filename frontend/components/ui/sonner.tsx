"use client";

import { useEffect, useState } from "react";
import {
  AlertCircleIcon,
  CheckIcon,
  InfoIcon,
  Loader2Icon,
} from "lucide-react";
import { Toaster as Sonner, type ToasterProps } from "sonner";

export function Toaster(props: ToasterProps) {
  const [theme, setTheme] = useState<"light" | "dark">("light");

  useEffect(() => {
    const root = document.documentElement;
    const sync = () =>
      setTheme(root.classList.contains("dark") ? "dark" : "light");
    sync();

    const observer = new MutationObserver(sync);
    observer.observe(root, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);

  return (
    <Sonner
      theme={theme}
      position="top-center"
      className="toaster group"
      closeButton={false}
      icons={{
        success: (
          <CheckIcon
            className="size-4"
            style={{ color: "var(--foreground)" }}
            aria-hidden
          />
        ),
        error: (
          <AlertCircleIcon
            className="size-4"
            style={{ color: "var(--error)" }}
            aria-hidden
          />
        ),
        info: (
          <InfoIcon
            className="size-4"
            style={{ color: "var(--muted-foreground)" }}
            aria-hidden
          />
        ),
        warning: (
          <AlertCircleIcon
            className="size-4"
            style={{ color: "var(--error)" }}
            aria-hidden
          />
        ),
        loading: (
          <Loader2Icon
            className="size-4 animate-spin"
            style={{ color: "var(--muted-foreground)" }}
            aria-hidden
          />
        ),
      }}
      toastOptions={{
        classNames: {
          toast:
            "!rounded-2xl !border !border-border !bg-background !px-4 !py-3 !text-foreground !shadow-none",
          title: "!text-sm !font-medium",
          description: "!text-sm !text-muted-foreground",
          icon: "!mt-0.5",
          actionButton:
            "!rounded-lg !bg-foreground !px-2.5 !py-1 !text-xs !font-medium !text-background",
          cancelButton:
            "!rounded-lg !bg-muted !px-2.5 !py-1 !text-xs !font-medium !text-foreground",
          error: "toast-error",
        },
      }}
      {...props}
    />
  );
}
