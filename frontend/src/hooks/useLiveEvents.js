import { useEffect, useRef } from "react";
import { subscribeLive } from "../stores/liveStore";

/**
 * Call `handler(event)` for live events whose type matches `types`.
 * Pass `throttleMs` to coalesce bursts (e.g. progress updates) into one call.
 */
export function useLiveEvents(types, handler, { jobId, throttleMs = 0 } = {}) {
  const handlerRef = useRef(handler);
  handlerRef.current = handler;
  const key = Array.isArray(types) ? types.join(",") : types;

  useEffect(() => {
    const wanted = new Set(key.split(","));
    let timer = null;
    let pending = null;
    const unsubscribe = subscribeLive((event) => {
      if (!wanted.has(event.type) && !wanted.has("*")) return;
      if (jobId && event.job_id && event.job_id !== jobId) return;
      if (!throttleMs) {
        handlerRef.current(event);
        return;
      }
      pending = event;
      if (!timer) {
        timer = setTimeout(() => {
          timer = null;
          handlerRef.current(pending);
        }, throttleMs);
      }
    });
    return () => {
      unsubscribe();
      clearTimeout(timer);
    };
  }, [key, jobId, throttleMs]);
}
