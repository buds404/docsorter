import { describe, expect, it } from "vitest";
import { highlight } from "./DocumentViewer";

describe("highlight", () => {
  it("finds the source text across line breaks and case", () => {
    const text = "Invoice No: INV-77\nTotal Amount\nDue: 1,250.00";
    expect(highlight(text, "total amount due")).toEqual(["Invoice No: INV-77\n", "Total Amount\nDue", ": 1,250.00"]);
  });

  it("treats regex characters literally", () => {
    expect(highlight("Paid (cash) $5.00", "(cash) $5.00")?.[1]).toBe("(cash) $5.00");
    expect(highlight("a.b", "a*b")).toBeNull();
  });

  it("ignores empty or tiny needles", () => {
    expect(highlight("text", "")).toBeNull();
    expect(highlight("text", " t ")).toBeNull();
    expect(highlight("text", null)).toBeNull();
  });
});
