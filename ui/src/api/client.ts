const API_BASE = "/api";

/** Typed access to the local engine. Every call parses the payload it expects. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The server's own message from a JSON error body, else the status line. */
async function errorText(response: Response): Promise<string> {
  try {
    const payload: unknown = await response.json();
    if (isRecord(payload) && typeof payload["detail"] === "string") {
      return payload["detail"];
    }
  } catch {
    // Not a JSON error body: fall back to the status line.
  }
  return `${String(response.status)} ${response.statusText}`;
}

export async function request<T>(
  path: string,
  parse: (payload: unknown) => T,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("accept", "application/json");

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });

  if (!response.ok) {
    throw new ApiError(response.status, await errorText(response));
  }

  const payload: unknown = await response.json();
  return parse(payload);
}

export { API_BASE };
