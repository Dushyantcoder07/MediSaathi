// Fetch client for the MediSaathi backend.
// The base URL comes from VITE_API_BASE_URL (see .env.example).

const DEFAULT_BASE_URL = "http://localhost:8000/api/v1";

/**
 * Error thrown for every failed request. `code` is stable and meant to be
 * mapped to a plain-language message in the interface:
 * - `service_unreachable`: the request never reached the backend
 * - `unexpected_response`: the backend answered with something that is not the documented JSON
 * - any other code: taken from the backend error body {"error": {"code", "message"}}
 */
export class ApiError extends Error {
  constructor(code, message, { status = null, fields = [], errorId = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.fields = fields;
    this.errorId = errorId;
  }
}

export function getBaseUrl() {
  const url = import.meta.env.VITE_API_BASE_URL || DEFAULT_BASE_URL;
  return url.replace(/\/+$/, "");
}

async function readJson(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

/**
 * Send a request to the backend and return the parsed JSON body (null for 204).
 * `body`, when given, is sent as JSON.
 */
export async function apiRequest(path, { method = "GET", body, headers, signal } = {}) {
  const init = { method, signal, headers: { Accept: "application/json", ...headers } };
  if (body !== undefined) {
    if (typeof FormData !== "undefined" && body instanceof FormData) {
      // The browser sets the multipart boundary; never set Content-Type by hand.
      init.body = body;
    } else {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
  }

  let response;
  try {
    response = await fetch(`${getBaseUrl()}${path}`, init);
  } catch (err) {
    if (err?.name === "AbortError") throw err;
    throw new ApiError(
      "service_unreachable",
      "The service is not reachable. Please check your connection and try again.",
    );
  }

  if (response.status === 204) return null;

  const data = await readJson(response);

  if (!response.ok) {
    const e = data?.error;
    if (e && typeof e.code === "string") {
      throw new ApiError(e.code, e.message ?? "", {
        status: response.status,
        fields: e.fields ?? [],
        errorId: e.error_id ?? null,
      });
    }
    throw new ApiError("unexpected_response", "The service gave an unexpected answer. Please try again.", {
      status: response.status,
    });
  }

  if (data === null) {
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) return null; // a valid JSON null
    throw new ApiError("unexpected_response", "The service gave an unexpected answer. Please try again.", {
      status: response.status,
    });
  }
  return data;
}
