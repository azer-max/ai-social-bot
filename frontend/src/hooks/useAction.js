import { useCallback, useState } from "react";
import { toast } from "../stores/toastStore";

/** Wrap an async action with a pending flag and success/error toasts. */
export function useAction(action, { success, error = "Action failed", onDone } = {}) {
  const [pending, setPending] = useState(false);
  const run = useCallback(
    async (...args) => {
      setPending(true);
      try {
        const result = await action(...args);
        if (success) toast.success(typeof success === "function" ? success(result) : success, result?.message);
        onDone?.(result);
        return result;
      } catch (err) {
        toast.error(error, err.message);
        return undefined;
      } finally {
        setPending(false);
      }
    },
    [action, success, error, onDone]
  );
  return [run, pending];
}
