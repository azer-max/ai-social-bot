import { create } from "zustand";

const listeners = new Set();
let socket = null;
let retryTimer = null;
let retryDelay = 1000;

function connect(set) {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${protocol}://${window.location.host}/api/v1/ws`);
  socket.onopen = () => {
    retryDelay = 1000;
    set({ connected: true });
  };
  socket.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      listeners.forEach((listener) => listener(data));
    } catch {
      /* ignore malformed frames */
    }
  };
  socket.onclose = (event) => {
    set({ connected: false });
    socket = null;
    if (event.code === 4401) return;
    retryTimer = setTimeout(() => connect(set), retryDelay);
    retryDelay = Math.min(retryDelay * 2, 15000);
  };
}

export const useLiveStore = create((set) => ({
  connected: false,
  start() {
    if (!socket) connect(set);
  },
  stop() {
    clearTimeout(retryTimer);
    socket?.close();
    socket = null;
    set({ connected: false });
  },
}));

export function subscribeLive(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
