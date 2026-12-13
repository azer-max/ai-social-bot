import { create } from "zustand";

let counter = 0;

export const useToastStore = create((set, get) => ({
  toasts: [],
  push(toast) {
    const id = ++counter;
    const item = { id, tone: "info", duration: 4500, ...toast };
    set({ toasts: [...get().toasts, item] });
    if (item.duration) setTimeout(() => get().dismiss(id), item.duration);
    return id;
  },
  dismiss(id) {
    set({ toasts: get().toasts.filter((t) => t.id !== id) });
  },
}));

export const toast = {
  success: (title, message) => useToastStore.getState().push({ tone: "success", title, message }),
  error: (title, message) => useToastStore.getState().push({ tone: "error", title, message, duration: 7000 }),
  info: (title, message) => useToastStore.getState().push({ tone: "info", title, message }),
  warning: (title, message) => useToastStore.getState().push({ tone: "warning", title, message }),
};
