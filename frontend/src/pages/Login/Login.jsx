import { Navigate, useLocation } from "react-router-dom";
import { useAuthStore } from "../../stores/authStore";
import LoginForm from "./sections/LoginForm/LoginForm";
import "./Login.css";

export default function Login() {
  const status = useAuthStore((s) => s.status);
  const location = useLocation();
  if (status === "authenticated") return <Navigate to={location.state?.from?.pathname || "/"} replace />;

  return (
    <main className="login-page">
      <div className="login-glow" aria-hidden />
      <LoginForm />
    </main>
  );
}
