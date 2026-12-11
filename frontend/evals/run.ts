import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { z } from "zod";

import { loadEnv } from "./load-env";

const evalCaseSchema = z.object({
  id: z.string().min(1),
  question: z.string().min(1),
  expect: z.enum(["sources", "refusal"]),
  minCitations: z.number().int().min(1).optional(),
  minLength: z.number().int().min(0).optional(),
  note: z.string().optional(),
});

const citationSchema = z.object({
  index: z.number().optional(),
  article: z.string().optional().default(""),
  code: z.string().optional().default(""),
  page: z.number().nullable().optional(),
  source_url: z.string().nullable().optional(),
  statut: z.string().nullable().optional(),
  excerpt: z.string().optional().default(""),
});

const streamEventSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("citation"), data: citationSchema }),
  z.object({ type: z.literal("token"), data: z.string() }),
  z.object({
    type: z.literal("done"),
    data: z.object({
      conversation_id: z.string().optional(),
      refused: z.boolean().optional(),
      disclaimer: z.string().optional(),
    }),
  }),
  z.object({
    type: z.literal("error"),
    data: z.object({ code: z.string(), message: z.string() }),
  }),
]);

type EvalCase = z.infer<typeof evalCaseSchema>;
type StreamEvent = z.infer<typeof streamEventSchema>;
type Citation = z.infer<typeof citationSchema>;

type CheckResult = {
  name: string;
  pass: boolean;
  detail: string;
};

type CaseResult = {
  id: string;
  question: string;
  expect: EvalCase["expect"];
  answer: string;
  citations: number;
  refused: boolean;
  durationMs: number;
  checks: CheckResult[];
  error?: string;
};

const DEFAULT_BASE_URL = "http://localhost:8000";

function formatSeconds(ms: number): string {
  return `${(ms / 1000).toFixed(1)}s`;
}

const REFUSAL_MARKERS = [
  "ne dispose pas de sources suffisantes",
  "ne contiennent pas d'information",
  "ne contiennent aucune information",
  "ne permettent pas de répondre",
  "sources fournies ne contiennent",
  "aucune source pertinente",
];

function isExplicitRefusal(answer: string): boolean {
  const normalized = answer.toLocaleLowerCase("fr");

  return REFUSAL_MARKERS.some((marker) => normalized.includes(marker));
}

function percentile(values: number[], ratio: number): number {
  if (values.length === 0) {
    return 0;
  }

  const sorted = [...values].sort((a, b) => a - b);
  const index = Math.min(
    sorted.length - 1,
    Math.max(0, Math.ceil(ratio * sorted.length) - 1),
  );

  return sorted[index];
}

function expectedChecks(testCase: EvalCase): string[] {
  const names = ["http"];

  if (testCase.expect === "sources") {
    names.push("citations", "not_refused");

    if (testCase.minLength !== undefined) {
      names.push("answer_length");
    }
  } else {
    names.push("refusal");
  }

  return names;
}

function failedChecks(testCase: EvalCase, detail: string): CheckResult[] {
  return expectedChecks(testCase).map((name) => ({
    name,
    pass: false,
    detail: name === "http" ? detail : "non exécuté",
  }));
}

async function runCase(
  testCase: EvalCase,
  baseUrl: string,
): Promise<CaseResult> {
  const started = performance.now();
  let response: Response;

  try {
    response = await fetch(`${baseUrl}/api/v1/query`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({ question: testCase.question, stream: true }),
    });
  } catch (error) {
    return {
      id: testCase.id,
      question: testCase.question,
      expect: testCase.expect,
      answer: "",
      citations: 0,
      refused: false,
      durationMs: performance.now() - started,
      checks: failedChecks(
        testCase,
        error instanceof Error ? error.message : String(error),
      ),
      error: "backend injoignable",
    };
  }

  if (!response.ok) {
    return {
      id: testCase.id,
      question: testCase.question,
      expect: testCase.expect,
      answer: "",
      citations: 0,
      refused: false,
      durationMs: performance.now() - started,
      checks: failedChecks(testCase, `HTTP ${response.status}`),
      error: `HTTP ${response.status}`,
    };
  }

  if (!response.body) {
    return {
      id: testCase.id,
      question: testCase.question,
      expect: testCase.expect,
      answer: "",
      citations: 0,
      refused: false,
      durationMs: performance.now() - started,
      checks: failedChecks(testCase, "flux SSE absent"),
      error: "flux SSE absent",
    };
  }

  const citations = new Map<number, Citation>();
  let answer = "";
  let refused = false;
  let completed = false;
  let failure: string | undefined;

  const handleLine = (rawLine: string): void => {
    const line = rawLine.trimEnd();

    if (!line.startsWith("data:")) {
      return;
    }

    const payload = line.slice(5).trim();

    if (!payload || payload === "[DONE]") {
      return;
    }

    let event: StreamEvent;

    try {
      event = streamEventSchema.parse(JSON.parse(payload) as unknown);
    } catch (error) {
      throw new Error(
        `événement SSE invalide: ${error instanceof Error ? error.message : String(error)}`,
      );
    }

    switch (event.type) {
      case "citation": {
        const index = event.data.index ?? citations.size + 1;
        citations.set(index, event.data);
        break;
      }
      case "token": {
        answer += event.data;
        break;
      }
      case "done": {
        refused = event.data.refused === true;
        completed = true;
        break;
      }
      case "error": {
        if (event.data.code === "NO_SOURCES") {
          refused = true;
          completed = true;
        } else {
          throw new Error(`${event.data.code}: ${event.data.message}`);
        }
        break;
      }
    }
  };

  const consumeBlock = (block: string): void => {
    for (const line of block.split("\n")) {
      handleLine(line);
    }
  };

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();

      if (done) {
        break;
      }

      buffer += decoder.decode(value, { stream: true });

      let boundary = buffer.indexOf("\n\n");

      while (boundary >= 0) {
        consumeBlock(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");
      }
    }

    if (buffer.trim()) {
      consumeBlock(buffer);
    }
  } catch (error) {
    failure = error instanceof Error ? error.message : String(error);
  } finally {
    reader.releaseLock();
  }

  const durationMs = performance.now() - started;

  if (failure) {
    return {
      id: testCase.id,
      question: testCase.question,
      expect: testCase.expect,
      answer,
      citations: citations.size,
      refused,
      durationMs,
      checks: failedChecks(testCase, failure),
      error: failure,
    };
  }

  if (!completed) {
    return {
      id: testCase.id,
      question: testCase.question,
      expect: testCase.expect,
      answer,
      citations: citations.size,
      refused,
      durationMs,
      checks: failedChecks(testCase, "flux SSE interrompu"),
      error: "flux SSE interrompu",
    };
  }

  const checks: CheckResult[] = [
    { name: "http", pass: true, detail: `HTTP ${response.status}` },
  ];

  if (testCase.expect === "sources") {
    const minimum = testCase.minCitations ?? 1;
    checks.push({
      name: "citations",
      pass: citations.size >= minimum,
      detail: `${citations.size} citation(s), minimum ${minimum}`,
    });
    checks.push({
      name: "not_refused",
      pass: refused === false,
      detail: refused ? "réponse refusée" : "réponse acceptée",
    });

    if (testCase.minLength !== undefined) {
      const length = answer.trim().length;
      checks.push({
        name: "answer_length",
        pass: length >= testCase.minLength,
        detail: `${length} caractères, minimum ${testCase.minLength}`,
      });
    }
  } else {
    const explicit = isExplicitRefusal(answer);
    checks.push({
      name: "refusal",
      pass: refused || explicit,
      detail: refused
        ? "refus explicite (métadonnées)"
        : explicit
          ? "refus détecté dans le texte"
          : "pas de refus",
    });
  }

  return {
    id: testCase.id,
    question: testCase.question,
    expect: testCase.expect,
    answer,
    citations: citations.size,
    refused,
    durationMs,
    checks,
  };
}

function printUsage(): void {
  console.log(`Usage: npm run eval -- [options]

Évalue l'API RAG de bout en bout (retrieval + génération + citations).
Le backend FastAPI doit être démarré (make serve).

Options:
  --base-url=http://localhost:8000  URL du backend
  --only=id1,id2                    Exécute seulement ces cas
  --min-score=0.9                   Seuil de réussite entre 0 et 1
  --delay=0                         Pause entre deux cas en ms
  --json                            Sortie JSON pour la CI
  -h, --help                        Affiche cette aide`);
}

async function main(): Promise<void> {
  const args = process.argv.slice(2);

  if (args.includes("-h") || args.includes("--help")) {
    printUsage();
    return;
  }

  const getOption = (name: string): string | undefined => {
    const prefix = `--${name}=`;
    const arg = args.find((candidate) => candidate.startsWith(prefix));

    return arg?.slice(prefix.length);
  };

  const only = getOption("only");
  const json = args.includes("--json");
  const minScoreRaw = getOption("min-score");
  const minScore = minScoreRaw === undefined ? 0.9 : Number(minScoreRaw);
  const delayRaw = getOption("delay");
  const delayMs = delayRaw === undefined ? 0 : Number(delayRaw);
  const loaded = loadEnv();
  const baseUrl = (
    getOption("base-url") ??
    process.env.KEBAA_API_URL ??
    process.env.NEXT_PUBLIC_API_URL ??
    DEFAULT_BASE_URL
  ).replace(/\/+$/, "");

  if (!Number.isFinite(minScore) || minScore < 0 || minScore > 1) {
    throw new Error("--min-score doit être un nombre entre 0 et 1.");
  }

  if (!Number.isFinite(delayMs) || delayMs < 0) {
    throw new Error("--delay doit être un nombre positif en millisecondes.");
  }

  const questionsPath = fileURLToPath(
    new URL("./questions.json", import.meta.url),
  );
  const cases = z
    .array(evalCaseSchema)
    .parse(JSON.parse(readFileSync(questionsPath, "utf8")) as unknown);
  const uniqueIds = new Set(cases.map((testCase) => testCase.id));

  if (uniqueIds.size !== cases.length) {
    throw new Error("Les identifiants de cas doivent être uniques.");
  }

  const onlyIds = only
    ?.split(",")
    .map((id) => id.trim())
    .filter(Boolean);
  const selected = onlyIds
    ? cases.filter((testCase) => onlyIds.includes(testCase.id))
    : cases;

  if (selected.length === 0) {
    throw new Error(`Aucun cas ne correspond à --only=${only}.`);
  }

  const expectedById = new Map(
    selected.map((testCase) => [
      testCase.id,
      expectedChecks(testCase).length,
    ]),
  );

  if (!json) {
    console.log("=== Évaluation RAG Keba (API de bout en bout) ===");
    console.log(`Backend: ${baseUrl}`);
    console.log(
      `Cas: ${selected.length} | Environnement: ${loaded.length} fichier(s)`,
    );
    console.log("");
  }

  const results: CaseResult[] = [];
  const idWidth = Math.max(...selected.map((testCase) => testCase.id.length));

  for (const [index, testCase] of selected.entries()) {
    const result = await runCase(testCase, baseUrl);
    results.push(result);

    if (!json) {
      const passed = result.checks.filter((check) => check.pass).length;
      const expected = expectedById.get(result.id) ?? 0;
      const status = result.error ? "ERROR" : passed === expected ? "ok" : "FAIL";

      console.log(
        `[${status.padEnd(5)}] ${result.id.padEnd(idWidth)}  ${passed}/${expected}  citations ${String(result.citations).padStart(2)}  ${formatSeconds(result.durationMs)}`,
      );

      if (result.error) {
        console.log(`        erreur: ${result.error}`);
      }

      for (const check of result.checks.filter((item) => !item.pass)) {
        console.log(`        - ${check.name}: ${check.detail}`);
      }
    }

    if (index < selected.length - 1 && delayMs > 0) {
      await new Promise((resolve) => setTimeout(resolve, delayMs));
    }
  }

  const totalChecks = results.reduce(
    (sum, result) => sum + (expectedById.get(result.id) ?? 0),
    0,
  );
  const passedChecks = results.reduce(
    (sum, result) => sum + result.checks.filter((check) => check.pass).length,
    0,
  );
  const fullyPassing = results.filter((result) => {
    const expected = expectedById.get(result.id) ?? 0;

    return (
      !result.error &&
      result.checks.filter((check) => check.pass).length === expected
    );
  }).length;
  const score = totalChecks === 0 ? 0 : passedChecks / totalChecks;
  const durations = results
    .filter((result) => !result.error)
    .map((result) => result.durationMs);
  const citationTotal = results.reduce(
    (sum, result) => sum + result.citations,
    0,
  );

  if (json) {
    console.log(
      JSON.stringify(
        {
          baseUrl,
          score,
          passedChecks,
          totalChecks,
          fullyPassing,
          citationTotal,
          cases: results,
        },
        null,
        2,
      ),
    );
  } else {
    console.log("");
    console.log("---");
    console.log(
      `Contrôles: ${passedChecks}/${totalChecks} (${Math.round(score * 100)}%)`,
    );
    console.log(`Cas complets: ${fullyPassing}/${results.length}`);
    console.log(
      `Latence: p50 ${formatSeconds(percentile(durations, 0.5))} | p95 ${formatSeconds(percentile(durations, 0.95))}`,
    );
    console.log(`Citations retournées: ${citationTotal}`);

    if (results.some((result) => result.error === "backend injoignable")) {
      console.log("");
      console.log(
        "Backend injoignable. Démarrez-le avec `make serve` puis relancez.",
      );
    }
  }

  if (score < minScore) {
    console.error(
      `\nScore ${Math.round(score * 100)}% inférieur au seuil ${Math.round(minScore * 100)}%.`,
    );
    process.exitCode = 1;
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
