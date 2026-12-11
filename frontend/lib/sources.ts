export type LegalSource = {
  title: string;
  article?: string;
  page?: string;
};

const SOURCES_START = /(?:^|\n):::sources\b[^\n]*\n?/;
const SOURCES_END = /(?:^|\n)[ \t]*:::[ \t]*(?=\r?\n|$)/;

function normalizeArticle(value?: string): string | undefined {
  const article = value?.trim();
  if (!article) return undefined;
  return /^art\.?\s/i.test(article) ? article : `art. ${article}`;
}

function normalizePage(value?: string): string | undefined {
  const page = value?.trim();
  if (!page) return undefined;
  return /^p\.?\s/i.test(page)
    ? page.replace(/^p\.?\s*/i, "p. ")
    : `p. ${page}`;
}

export function parseSourceLine(line: string): LegalSource | null {
  const [titleRaw, articleRaw, pageRaw] = line
    .split("|")
    .map((part) => part.trim());

  const title = titleRaw?.trim();
  if (!title) return null;

  return {
    title,
    article: normalizeArticle(articleRaw),
    page: normalizePage(pageRaw),
  };
}

export function formatSource(source: LegalSource): string {
  return [source.title, source.article, source.page]
    .filter((part): part is string => Boolean(part))
    .join(" · ");
}

/**
 * Removes the trailing `:::sources ... :::` block from an assistant answer and
 * returns its references separately. An unterminated block (while streaming)
 * is stripped too so raw markers never flash in the conversation.
 */
export function parseSources(markdown: string): {
  content: string;
  sources: LegalSource[];
} {
  const start = SOURCES_START.exec(markdown);

  if (!start) {
    return { content: markdown.trimEnd(), sources: [] };
  }

  const afterStart = markdown.slice(start.index + start[0].length);
  const end = SOURCES_END.exec(afterStart);
  const block = end ? afterStart.slice(0, end.index) : afterStart;

  const sources = block
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line.length > 0)
    .map(parseSourceLine)
    .filter((source): source is LegalSource => source !== null);

  return {
    content: markdown.slice(0, start.index).trimEnd(),
    sources,
  };
}
