import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");

const CODE_DIRS = [
  "app",
  "components",
  "features",
  "hooks",
  "lib",
  "services",
  "types",
  "styles",
];

const QUARANTINED_PATTERNS = [
  /non-authoritative/i,
  /-crop-defect\.png/i,
  /-trace\.svg/i,
  /-upscaled\.png/i,
  /\/brand\/icons\//i,
  /\/brand\/favicons\//i,
];

function collectFiles(dirPath: string): string[] {
  if (!fs.existsSync(dirPath)) return [];
  const entries = fs.readdirSync(dirPath, { withFileTypes: true });
  const results: string[] = [];
  for (const entry of entries) {
    const full = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectFiles(full));
    } else if (/\.(ts|tsx|css|mjs|js)$/.test(entry.name)) {
      results.push(full);
    }
  }
  return results;
}

function stripComments(source: string): string {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/\/\/.*$/gm, "");
}

describe("PH-IMPL-001 Brand Quarantine & Security Storage Guard", () => {
  it("contains only the 6 approved staging horizontal logos in frontend/public/brand/logos", () => {
    const logosDir = path.join(FRONTEND_ROOT, "public", "brand", "logos");
    const files = fs.readdirSync(logosDir).sort();
    expect(files).toEqual([
      "psychhub-logo-horizontal-black.png",
      "psychhub-logo-horizontal-full-colour-1200w.png",
      "psychhub-logo-horizontal-full-colour-800w.png",
      "psychhub-logo-horizontal-full-colour.png",
      "psychhub-logo-horizontal-midnight-navy.png",
      "psychhub-logo-horizontal-white.png",
    ]);

    expect(
      fs.existsSync(path.join(FRONTEND_ROOT, "public", "brand", "icons")),
    ).toBe(false);
    expect(
      fs.existsSync(path.join(FRONTEND_ROOT, "public", "brand", "favicons")),
    ).toBe(false);
  });

  it("imports zero quarantined assets and executes zero Web Storage calls in application code", () => {
    const sourceFiles = CODE_DIRS.flatMap((dir) =>
      collectFiles(path.join(FRONTEND_ROOT, dir)),
    );
    expect(sourceFiles.length).toBeGreaterThan(0);

    for (const file of sourceFiles) {
      const rawContent = fs.readFileSync(file, "utf8");
      const executableCode = stripComments(rawContent);

      for (const pattern of QUARANTINED_PATTERNS) {
        expect(
          executableCode,
          `Quarantined reference ${pattern} found in ${file}`,
        ).not.toMatch(pattern);
      }

      expect(
        executableCode,
        `Web Storage usage found in ${file}`,
      ).not.toMatch(/\b(localStorage|sessionStorage)\b/);
    }
  });
});
