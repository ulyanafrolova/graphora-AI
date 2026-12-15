// Keeps the login token of the current browser session.

const KEY = "shop.token";

export function storeToken(token: string): void {
  window.sessionStorage.setItem(KEY, token);
}

export function clearToken(): void {
  window.sessionStorage.removeItem(KEY);
}
