import { LogOut, Sparkles, X } from "lucide-react";
import { NavLink } from "react-router-dom";
import { NAVIGATION } from "../../data/navigation";
import { useAuthStore } from "../../stores/authStore";
import "./Sidebar.css";

export default function Sidebar({ open, onClose }) {
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);

  return (
    <>
      <div className={`sidebar-backdrop ${open ? "is-open" : ""}`} onClick={onClose} aria-hidden />
      <aside className={`sidebar ${open ? "is-open" : ""}`} aria-label="Main navigation">
        <div className="sidebar-brand">
          <span className="sidebar-logo" aria-hidden>
            <Sparkles size={16} />
          </span>
          <span className="sidebar-name">AI Social Studio</span>
          <button type="button" className="sidebar-close" onClick={onClose} aria-label="Close navigation">
            <X size={18} />
          </button>
        </div>
        <nav className="sidebar-nav">
          {NAVIGATION.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `sidebar-link ${isActive ? "is-active" : ""}`} onClick={onClose}>
              <Icon size={17} aria-hidden />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="sidebar-user">
            <span className="sidebar-avatar" aria-hidden>
              {(user?.name || user?.email || "?").slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0">
              <p className="sidebar-user-name">{user?.name}</p>
              <p className="sidebar-user-email">{user?.email}</p>
            </div>
          </div>
          <button type="button" className="sidebar-link" onClick={logout}>
            <LogOut size={17} aria-hidden />
            <span>Sign out</span>
          </button>
        </div>
      </aside>
    </>
  );
}
