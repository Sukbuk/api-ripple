import { describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";

describe("api client", () => {
  it("throws ApiError with job_active detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        text: async () =>
          JSON.stringify({ detail: { error: "job_active", job: { id: 3, kind: "sync" } } }),
        headers: new Headers({ "content-type": "application/json" }),
      }),
    );
    try {
      await api("/api/jobs");
      expect.fail("expected throw");
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).status).toBe(409);
      expect((err as ApiError).code).toBe("job_active");
    }
  });
});
