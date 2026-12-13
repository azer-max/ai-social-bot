import { create } from "zustand";
import { authApi } from "../services/endpoints";

export const useAuthStore = create((set) => ({
  user: null,
  status: "idle",
  async bootstrap() {
    set({ status: "loading" });
    try {
      const user = await authApi.me();
      set({ user, status: "authenticated" });
    } catch {
      set({ user: null, status: "anonymous" });
    }
  },
  async login(email, password) {
    const user = await authApi.login(email, password);
    set({ user, status: "authenticated" });
    return user;
  },
  async logout() {
    try {
      await authApi.logout();
    } finally {
      set({ user: null, status: "anonymous" });
    }
  },
  expire() {
    set({ user: null, status: "anonymous" });
  },
}));
