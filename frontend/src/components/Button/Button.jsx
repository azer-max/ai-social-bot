import { Link } from "react-router-dom";
import { Loader2 } from "lucide-react";
import "./Button.css";

export default function Button({
  children,
  variant = "secondary",
  size = "md",
  icon: Icon,
  loading = false,
  disabled,
  to,
  href,
  className = "",
  type = "button",
  ...props
}) {
  const classes = `btn btn-${variant} btn-${size} ${className}`;
  const content = (
    <>
      {loading ? <Loader2 className="btn-icon btn-spin" aria-hidden /> : Icon ? <Icon className="btn-icon" aria-hidden /> : null}
      {children && <span>{children}</span>}
    </>
  );
  if (to) {
    return (
      <Link to={to} className={classes} {...props}>
        {content}
      </Link>
    );
  }
  if (href) {
    return (
      <a href={href} className={classes} {...props}>
        {content}
      </a>
    );
  }
  return (
    <button type={type} className={classes} disabled={disabled || loading} {...props}>
      {content}
    </button>
  );
}
