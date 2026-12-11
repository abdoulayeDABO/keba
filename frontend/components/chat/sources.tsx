import { formatSource, type LegalSource } from "@/lib/sources";

export function Sources({ sources }: { sources: LegalSource[] }) {
  if (sources.length === 0) return null;

  return (
    <section aria-label="Sources" className="mt-5 border-t border-border pt-3">
      <ul className="space-y-1">
        {sources.map((source, index) => (
          <li
            key={`${source.title}-${source.article ?? ""}-${source.page ?? ""}-${index}`}
            className="flex gap-2 font-sans text-xs leading-5 text-muted-foreground"
          >
            <span aria-hidden className="shrink-0 select-none">
              •
            </span>
            <span>{formatSource(source)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
