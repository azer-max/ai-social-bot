import { LogIn, Sparkles } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import { useAuthStore } from "../../../../stores/authStore";
import "./LoginForm.css";

export default function LoginForm() {
  const login = useAuthStore((s) => s.login);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      await login(email.trim(), password);
    } catch (err) {
      setError(err.message || "Sign in failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="login-card animate-fade-in" onSubmit={handleSubmit}>
      <div className="login-logo" aria-hidden>
        <Sparkles size={22} />
      </div>
      <h1 className="login-title">AI Social Studio</h1>
      <p className="login-subtitle">Sign in to manage your content pipeline.</p>

      <label className="label" htmlFor="login-email">
        Email
      </label>
      <input id="login-email" type="email" className="field" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />

      <label className="label" htmlFor="login-password">
        Password
      </label>
      <input
        id="login-password"
        type="password"
        className="field"
        autoComplete="current-password"
        required
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />

      {error && (
        <p className="login-error" role="alert">
          {error}
        </p>
      )}

      <Button type="submit" variant="primary" icon={LogIn} loading={pending} className="login-submit">
        Sign in
      </Button>
      <p className="login-hint">The admin account is created from ADMIN_EMAIL / ADMIN_PASSWORD in backend/.env.</p>
    </form>
  );
}
