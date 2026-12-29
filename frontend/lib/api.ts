let refreshPromise: Promise<string | null> | null = null;

export function createAuthenticatedFetch(
  getAccessToken: () => string | null,
  refreshSession: () => Promise<string | null>,
  baseURL: string
) {
  return async function authenticatedFetch(
    input: RequestInfo | URL,
    init: RequestInit = {}
  ): Promise<Response> {
    const makeRequest = (token: string | null) => {
      const headers = new Headers(
        input instanceof Request ? input.headers : undefined
      );

      new Headers(init.headers).forEach((value, key) => {
        headers.set(key, value);
      });

      if (token) {
        headers.set("Authorization", `Bearer ${token}`);
      } else {
        headers.delete("Authorization");
      }

      const requestInput =
        input instanceof Request
          ? input.clone()
          : new URL(input.toString(), `${baseURL}/`);

      return fetch(requestInput, {
        ...init,
        headers,
        credentials: "include",
      });
    };

    const response = await makeRequest(getAccessToken());

    if (response.status !== 401) {
      return response;
    }

    if (!refreshPromise) {
      refreshPromise = refreshSession().finally(() => {
        refreshPromise = null;
      });
    }

    const newToken = await refreshPromise;

    if (!newToken) {
      return response;
    }

    return makeRequest(newToken);
  };
}