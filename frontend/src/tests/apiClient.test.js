import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest } from "../api/client.js";

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("apiRequest", () => {
  it("uses the base URL from VITE_API_BASE_URL", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "http://example.test/api/v1/");
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ status: "ok" }));
    vi.stubGlobal("fetch", fetchMock);

    const data = await apiRequest("/health");

    expect(data).toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("http://example.test/api/v1/health");
  });

  it("sends a JSON body with the right content type", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "http://example.test/api/v1");
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 1 }, 201));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/profiles", { method: "POST", body: { name: "Asha" } });

    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("POST");
    expect(init.headers["Content-Type"]).toBe("application/json");
    expect(init.body).toBe(JSON.stringify({ name: "Asha" }));
  });

  it("turns a network failure into a service_unreachable error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const err = await apiRequest("/health").catch((e) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("service_unreachable");
    expect(err.message).toMatch(/not reachable/i);
  });

  it("surfaces the backend error body as an ApiError with its code", async () => {
    const body = {
      error: {
        code: "validation_error",
        message: "Please check the highlighted fields.",
        fields: [{ field: "age", message: "Age must be from 0 to 120." }],
        error_id: "abc123",
      },
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(body, 422)));

    const err = await apiRequest("/profiles", { method: "POST", body: {} }).catch((e) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("validation_error");
    expect(err.message).toBe("Please check the highlighted fields.");
    expect(err.status).toBe(422);
    expect(err.fields).toEqual(body.error.fields);
    expect(err.errorId).toBe("abc123");
  });

  it("reports an error answer that is not JSON as unexpected_response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>Bad gateway</html>", { status: 502 })));

    const err = await apiRequest("/health").catch((e) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("unexpected_response");
    expect(err.status).toBe(502);
  });

  it("returns null for a 204 answer", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));

    await expect(apiRequest("/profiles/1", { method: "DELETE" })).resolves.toBeNull();
  });
});
