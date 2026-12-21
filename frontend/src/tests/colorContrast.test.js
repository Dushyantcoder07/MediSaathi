import { describe, expect, it } from "vitest";
import tailwindConfig from "../../tailwind.config.js";

const MIN_TEXT_CONTRAST = 4.5;
const MIN_CONTROL_PX = 44;

const { colors, minHeight, minWidth } = tailwindConfig.theme.extend;

// WCAG 2.x relative luminance and contrast ratio for "#RRGGBB" colours.
function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

describe("colour contrast", () => {
  it("computes known reference ratios", () => {
    expect(contrast("#000000", "#FFFFFF")).toBeCloseTo(21, 5);
    expect(contrast("#FFFFFF", "#FFFFFF")).toBeCloseTo(1, 5);
    expect(contrast("#767676", "#FFFFFF")).toBeGreaterThan(4.5); // known AA grey
  });

  it("has four indicators", () => {
    expect(Object.keys(colors.indicator).sort()).toEqual(["caution", "high", "information", "verify"]);
  });

  it.each(Object.entries(colors.indicator))("indicator %s passes 4.5:1", (_name, pair) => {
    expect(contrast(pair.fg, pair.bg)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
  });

  it("page text on page background passes 4.5:1", () => {
    expect(contrast(colors.ink, colors.surface)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
  });

  it("white text on the primary colour passes 4.5:1", () => {
    expect(contrast("#FFFFFF", colors.primary)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
  });

  it("focus ring is clearly visible against the page background", () => {
    expect(contrast(colors.focus, colors.surface)).toBeGreaterThanOrEqual(3);
  });

  it("indicator colours are distinct from each other", () => {
    const backgrounds = Object.values(colors.indicator).map((p) => p.bg);
    expect(new Set(backgrounds).size).toBe(backgrounds.length);
  });
});

describe("control size tokens", () => {
  it("minimum control size is 48 px and above the 44 px floor", () => {
    expect(minHeight.control).toBe("48px");
    expect(minWidth.control).toBe("48px");
    expect(parseInt(minHeight.control, 10)).toBeGreaterThanOrEqual(MIN_CONTROL_PX);
    expect(parseInt(minWidth.control, 10)).toBeGreaterThanOrEqual(MIN_CONTROL_PX);
  });
});
