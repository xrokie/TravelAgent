const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8008";

async function request<T>(
  path: string,
  options: RequestInit & { authToken?: string } = {}
): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const headers: HeadersInit = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (options.authToken) {
    headers["Authorization"] = `Bearer ${options.authToken}`;
  }
  const res = await fetch(url, {
    ...options,
    headers,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed with status ${res.status}`);
  }
  return (await res.json()) as T;
}

export const apiClient = {
  get: <T>(path: string, authToken?: string) =>
    request<T>(path, { method: "GET", authToken }),
  post: <T>(path: string, body: unknown, authToken?: string) =>
    request<T>(path, {
      method: "POST",
      body: JSON.stringify(body),
      authToken,
    }),
  delete: <T>(path: string, authToken?: string) =>
    request<T>(path, { method: "DELETE", authToken }),
};
