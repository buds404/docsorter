import { describe, expect, it } from "vitest";
import { precheck } from "./uploads";

const file = (name: string, size: number) => new File([new Uint8Array(size)], name);

describe("upload precheck", () => {
  it("accepts supported files", () => {
    expect(precheck(file("invoice.PDF", 10), 25)).toBeNull();
    expect(precheck(file("scan.jpeg", 10), 25)).toBeNull();
  });

  it("rejects unsupported, empty and oversized files", () => {
    expect(precheck(file("macro.exe", 10), 25)).toMatch(/Unsupported/);
    expect(precheck(file("noextension", 10), 25)).toMatch(/Unsupported/);
    expect(precheck(file("empty.pdf", 0), 25)).toMatch(/empty/);
    expect(precheck(file("big.pdf", 2 * 1024 * 1024 + 1), 2)).toMatch(/larger than 2 MB/);
  });
});
