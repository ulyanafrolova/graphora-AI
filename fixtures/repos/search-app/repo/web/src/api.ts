// Calls of the shop backend.

import { post } from "./transport";

export function login(email: string, password: string): Promise<unknown> {
  return post("/login", { email, password });
}

export function charge(orderId: string, amount: number): Promise<unknown> {
  return post("/checkout", { order: orderId, amount });
}
