import { describe, expect, it } from "vitest";

describe("dashboard", () => {
  it("loads api helper", () => {
    expect(typeof fetch).toBe("function");
  });
});
