// Sends requests through a client given by the page, so tests can replace it.

export interface Client {
  send(path: string, body: unknown): Promise<unknown>;
}

let client: Client | null = null;

export function useClient(next: Client): void {
  client = next;
}

export function post(path: string, body: unknown): Promise<unknown> {
  if (client === null) {
    throw new Error("no client configured");
  }
  return client.send(path, body);
}
