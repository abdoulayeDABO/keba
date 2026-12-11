"use client";

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentProps,
} from "react";
import { code } from "@streamdown/code";
import { BrainIcon, ChevronDownIcon } from "lucide-react";
import { Streamdown } from "streamdown";

import { Loader } from "@/components/ai-elements/loader";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

type ReasoningContextValue = {
  isStreaming: boolean;
  isOpen: boolean;
  duration?: number;
};

const ReasoningContext = createContext<ReasoningContextValue | null>(null);

export function useReasoning() {
  const context = useContext(ReasoningContext);
  if (!context) {
    throw new Error("Les composants Reasoning doivent être dans <Reasoning>.");
  }
  return context;
}

export type ReasoningProps = ComponentProps<typeof Collapsible> & {
  isStreaming?: boolean;
  defaultOpen?: boolean;
};

// const AUTO_CLOSE_DELAY = 1000;

// export function Reasoning({
//   isStreaming = false,
//   defaultOpen,
//   className,
//   children,
//   ...props
// }: ReasoningProps) {
//   const [isOpen, setIsOpen] = useState(defaultOpen ?? isStreaming);
//   const [duration, setDuration] = useState<number | undefined>(undefined);
//   const hasEverStreamed = useRef(isStreaming);
//   const [hasAutoClosed, setHasAutoClosed] = useState(false);
//   const startTime = useRef<number | null>(null);

//   useEffect(() => {
//     if (isStreaming) {
//       hasEverStreamed.current = true;
//       setHasAutoClosed(false);
//       setIsOpen(true);
//       if (startTime.current === null) {
//         startTime.current = Date.now();
//       }
//       return;
//     }

//     if (startTime.current !== null) {
//       setDuration(
//         Math.max(1, Math.round((Date.now() - startTime.current) / 1000)),
//       );
//       startTime.current = null;
//     }
//   }, [isStreaming]);

//   useEffect(() => {
//     if (
//       !hasEverStreamed.current ||
//       isStreaming ||
//       !isOpen ||
//       hasAutoClosed
//     ) {
//       return;
//     }

//     const timer = setTimeout(() => {
//       setIsOpen(false);
//       setHasAutoClosed(true);
//     }, AUTO_CLOSE_DELAY);

//     return () => clearTimeout(timer);
//   }, [isStreaming, isOpen, hasAutoClosed]);

//   const value = useMemo<ReasoningContextValue>(
//     () => ({ isStreaming, isOpen, duration }),
//     [isStreaming, isOpen, duration],
//   );

//   return (
//     <ReasoningContext.Provider value={value}>
//       <Collapsible
//         open={isOpen}
//         onOpenChange={(open) => setIsOpen(open)}
//         className={cn("not-prose mb-4", className)}
//         {...props}
//       >
//         {children}
//       </Collapsible>
//     </ReasoningContext.Provider>
//   );
// }

export function Reasoning({
  isStreaming = false,
  defaultOpen = false,
  className,
  children,
  ...props
}: ReasoningProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const [duration, setDuration] = useState<number | undefined>(undefined);
  const startTime = useRef<number | null>(null);

  useEffect(() => {
    if (isStreaming) {
      if (startTime.current === null) {
        startTime.current = Date.now();
      }
      return;
    }

    if (startTime.current !== null) {
      setDuration(
        Math.max(1, Math.round((Date.now() - startTime.current) / 1000)),
      );
      startTime.current = null;
    }
  }, [isStreaming]);

  const value = useMemo<ReasoningContextValue>(
    () => ({ isStreaming, isOpen, duration }),
    [isStreaming, isOpen, duration],
  );

  return (
    <ReasoningContext.Provider value={value}>
      <Collapsible
        open={isOpen}
        onOpenChange={(open) => setIsOpen(open)}
        className={cn("not-prose mb-4", className)}
        {...props}
      >
        {children}
      </Collapsible>
    </ReasoningContext.Provider>
  );
}

export function ReasoningTrigger({
  className,
  children,
  ...props
}: ComponentProps<typeof CollapsibleTrigger>) {
  const { isStreaming, isOpen, duration } = useReasoning();

  return (
    <CollapsibleTrigger
      className={cn(
        "flex min-h-10 w-full items-center gap-2 rounded-lg py-1 text-left text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
        className,
      )}
      {...props}
    >
      {children ?? (
        <>
          {isStreaming ? (
            <Loader label="Raisonnement en cours" className="size-4" />
          ) : (
            <BrainIcon className="size-4 shrink-0" aria-hidden />
          )}
          <span className="flex-1">
            {isStreaming
              ? "Raisonnement en cours"
              : duration
                ? `Raisonnement · ${duration} s`
                : "Raisonnement"}
          </span>
          <ChevronDownIcon
            aria-hidden
            className={cn(
              "size-4 shrink-0 transition-transform",
              isOpen ? "rotate-180" : "rotate-0",
            )}
          />
        </>
      )}
    </CollapsibleTrigger>
  );
}

export type ReasoningContentProps = ComponentProps<
  typeof CollapsibleContent
> & {
  children: string;
};

export function ReasoningContent({
  className,
  children,
  ...props
}: ReasoningContentProps) {
  return (
    <CollapsibleContent
      className={cn(
        "mt-3 border-l border-border pl-4 text-sm leading-6 text-muted-foreground data-[starting-style]:opacity-0 data-[ending-style]:opacity-0",
        className,
      )}
      {...props}
    >
      <Streamdown
        plugins={{ code }}
        className="text-sm [&>*:first-child]:mt-0 [&>*:last-child]:mb-0"
      >
        {children}
      </Streamdown>
    </CollapsibleContent>
  );
}
