import { create } from "zustand";
import { systemApi } from "../services/endpoints";

export const useStatusStore = create((set) => ({
  status: null,
  error: null,
  async refresh() {
    try {
      set({ status: await systemApi.status(), error: null });
    } catch (error) {
      set({ error: error.message });
    }
  },
}));
