import { describe, expect, it } from "vitest";
import { formatBytes, formatDate, formatMoney, percent, plural, timeAgo } from "./format";

describe("format helpers", () => {
  it("formats calendar dates without shifting the day", () => {
    expect(formatDate("2026-11-28")).toContain("28");
    expect(formatDate("2026-11-28")).toContain("2026");
    expect(formatDate(null)).toBe("");
    expect(formatDate("not a date")).toBe("not a date");
  });

  it("formats money with and without a currency", () => {
    expect(formatMoney("1250.5", "USD")).toMatch(/1,250\.50/);
    expect(formatMoney("1250.5")).toMatch(/1,250\.50/);
    expect(formatMoney("10", "XYZ1")).toMatch(/10\.00 XYZ1/);
    expect(formatMoney("", "USD")).toBe("");
    expect(formatMoney("abc")).toBe("abc");
  });

  it("formats sizes, percentages and plurals", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
    expect(percent(0.876)).toBe("88%");
    expect(percent(null)).toBe("");
    expect(plural(1, "document")).toBe("1 document");
    expect(plural(3, "document")).toBe("3 documents");
  });

  it("describes recent times relatively", () => {
    const now = Date.parse("2026-12-14T12:00:00Z");
    expect(timeAgo("2026-12-14T11:59:50Z", now)).toBe("just now");
    expect(timeAgo("2026-12-14T11:55:00Z", now)).toMatch(/5 minutes ago/);
    expect(timeAgo(null, now)).toBe("");
  });
});
