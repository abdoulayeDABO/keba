import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

function parseEnvFile(content: string): Record<string, string> {
  const values: Record<string, string> = {};

  for (const line of content.split(/\r?\n/)) {
    const trimmed = line.trim();

    if (!trimmed || trimmed.startsWith("#")) {
      continue;
    }

    const withoutExport = trimmed.startsWith("export ")
      ? trimmed.slice("export ".length)
      : trimmed;
    const separator = withoutExport.indexOf("=");

    if (separator === -1) {
      continue;
    }

    const key = withoutExport.slice(0, separator).trim();
    const rawValue = withoutExport.slice(separator + 1).trim();
    const value = rawValue.replace(/^(['"])(.*)\1$/, "$2");

    if (key) {
      values[key] = value;
    }
  }

  return values;
}

export function loadEnv(): string[] {
  const cwd = process.cwd();
  const files = [
    resolve(cwd, ".env.local"),
    resolve(cwd, ".env"),
    resolve(cwd, "../.env.local"),
    resolve(cwd, "../.env"),
  ];
  const loaded: string[] = [];

  for (const file of files) {
    if (!existsSync(file)) {
      continue;
    }

    const values = parseEnvFile(readFileSync(file, "utf8"));

    for (const [key, value] of Object.entries(values)) {
      if (process.env[key] === undefined) {
        process.env[key] = value;
      }
    }

    loaded.push(file);
  }

  return loaded;
}
