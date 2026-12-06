// Purpose: protects WCAG AA text contrast against token drift by reading the real globals.css.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";

const css = readFileSync(join(__dirname, "../app/globals.css"), "utf8");
const theme = css.slice(css.indexOf("@theme {"), css.indexOf("}", css.indexOf("@theme {")));

function token(name: string): string {
  const match = theme.match(new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6})`));
  if (!match) throw new Error(`token --color-${name} missing from @theme`);
  return match[1];
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const AA = 4.5;
const surfaces = ["canvas", "panel", "card", "raised"];

describe("contrast guard", () => {
  test("text tokens meet AA on every surface", () => {
    for (const fg of ["fg", "fg-2", "fg-muted"]) {
      for (const surface of surfaces) {
        expect(ratio(token(fg), token(surface)), `${fg} on ${surface}`).toBeGreaterThanOrEqual(AA);
      }
    }
  });

  test("brand and status colors meet AA", () => {
    expect(ratio(token("brand"), token("canvas")), "brand on canvas").toBeGreaterThanOrEqual(AA);
    for (const status of ["success", "warning", "error"]) {
      expect(ratio(token(status), token("card")), `${status} on card`).toBeGreaterThanOrEqual(AA);
    }
  });

  test("active nav text meets AA", () => {
    expect(ratio(token("on-nav-active"), token("nav-active"))).toBeGreaterThanOrEqual(AA);
  });

  test("tinted tile pairs meet AA", () => {
    expect(ratio(token("brand"), token("running-bg")), "brand on running-bg").toBeGreaterThanOrEqual(AA);
    expect(ratio(token("success"), token("success-bg")), "success on success-bg").toBeGreaterThanOrEqual(AA);
    expect(ratio(token("canvas"), token("brand")), "canvas on brand").toBeGreaterThanOrEqual(AA);
    for (const code of ["code-key", "code-string"]) {
      expect(ratio(token(code), token("canvas")), `${code} on canvas`).toBeGreaterThanOrEqual(AA);
    }
  });

  test("scatter and result pairs meet AA", () => {
    expect(ratio(token("warning"), token("canvas")), "search hit on plot well").toBeGreaterThanOrEqual(AA);
    expect(ratio(token("code-key"), token("raised")), "modality badge on row").toBeGreaterThanOrEqual(AA);
  });

  test("M3 on-colour pairs meet AA", () => {
    const pairs = [
      ["on-brand", "brand"],
      ["on-error", "error"],
      ["inverse-on-surface", "inverse-surface"],
      ["fg-2", "raised-2"],
    ];
    for (const [fg, bg] of pairs) {
      expect(ratio(token(fg), token(bg)), `${fg} on ${bg}`).toBeGreaterThanOrEqual(AA);
    }
  });

  test("scheme is white surfaces with blue accents", () => {
    for (const surface of ["canvas", "card"]) expect(luminance(token(surface)), surface).toBeGreaterThan(0.9);
    for (const accent of ["brand", "nav-active", "running-bg"]) {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(token(accent).slice(i, i + 2), 16));
      expect(b, `${accent} is blue`).toBeGreaterThan(Math.max(r, g));
    }
  });

  test("ratio rejects a known failing pair", () => {
    expect(ratio("#9ca3af", token("canvas"))).toBeLessThan(AA);
  });
});
