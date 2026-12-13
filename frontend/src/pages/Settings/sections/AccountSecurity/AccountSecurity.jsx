import { KeyRound } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import { authApi } from "../../../../services/endpoints";
import { useAuthStore } from "../../../../stores/authStore";
import { toast } from "../../../../stores/toastStore";
import "./AccountSecurity.css";

export default function AccountSecurity() {
  const user = useAuthStore((s) => s.user);
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [pending, setPending] = useState(false);
  const mismatch = form.confirm && form.next !== form.confirm;
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(event) {
    event.preventDefault();
    setPending(true);
    try {
      await authApi.changePassword(form.current, form.next);
      toast.success("Password updated");
      setForm({ current: "", next: "", confirm: "" });
    } catch (err) {
      toast.error("Could not change password", err.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card title="Account" subtitle={`Signed in as ${user?.email || ""}`}>
      <form className="account-security" onSubmit={submit}>
        <div>
          <label className="label" htmlFor="pw-current">
            Current password
          </label>
          <input id="pw-current" type="password" className="field" autoComplete="current-password" required value={form.current} onChange={set("current")} />
        </div>
        <div>
          <label className="label" htmlFor="pw-new">
            New password
          </label>
          <input id="pw-new" type="password" className="field" autoComplete="new-password" minLength={10} required value={form.next} onChange={set("next")} />
          <p className="settings-hint">At least 10 characters</p>
        </div>
        <div>
          <label className="label" htmlFor="pw-confirm">
            Confirm new password
          </label>
          <input id="pw-confirm" type="password" className="field" autoComplete="new-password" required value={form.confirm} onChange={set("confirm")} aria-invalid={Boolean(mismatch)} />
          {mismatch && <p className="account-security-error">Passwords do not match</p>}
        </div>
        <Button type="submit" icon={KeyRound} loading={pending} disabled={!form.current || form.next.length < 10 || form.next !== form.confirm}>
          Change password
        </Button>
      </form>
    </Card>
  );
}
