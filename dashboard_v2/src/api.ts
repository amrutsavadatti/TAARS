/** Every call to the backend goes through here. */

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export interface Account {
  name: string;
  email: string;
}

let onSignedOut = () => {};

/** Called when the server says the login has ended, on any request. */
export function whenSignedOut(handler: () => void) {
  onSignedOut = handler;
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  // The server only accepts a change made with the cookie if this header is there.
  const headers: Record<string, string> = { "X-Requested-With": "taars-dashboard" };
  // For a file, the browser writes the content type itself.
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: isForm ? body : body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Is it running?");
  }

  if (!response.ok) {
    // A wrong password is also a 401, but there is no login to end.
    if (response.status === 401 && path !== "/login") onSignedOut();
    throw new ApiError(response.status, await errorMessage(response));
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

async function errorMessage(response: Response): Promise<string> {
  const data = await response.json().catch(() => null);
  return typeof data?.detail === "string" ? data.detail : "Something went wrong. Try again.";
}

export const me = () => request<Account>("GET", "/me");
export const login = (email: string, password: string) =>
  request<Account>("POST", "/login", { email, password });
export const logout = () => request<void>("POST", "/logout");
