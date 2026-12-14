// Starts a checkout from the cart page.

import { charge } from "./api";
import { clearToken } from "./auth/session";

export async function startCheckout(orderId: string, amount: number): Promise<void> {
  try {
    await charge(orderId, amount);
  } catch (error) {
    clearToken();
    throw error;
  }
}
