import { useEffect } from "react";
import AppRoutes from "./routes/AppRoutes";
import ToastViewport from "./components/Toast/ToastViewport";
import { setUnauthorizedHandler } from "./services/api";
import { useAuthStore } from "./stores/authStore";

export default function App() {
  const bootstrap = useAuthStore((s) => s.bootstrap);
  const expire = useAuthStore((s) => s.expire);

  useEffect(() => {
    setUnauthorizedHandler(expire);
    bootstrap();
  }, [bootstrap, expire]);

  return (
    <>
      <AppRoutes />
      <ToastViewport />
    </>
  );
}
