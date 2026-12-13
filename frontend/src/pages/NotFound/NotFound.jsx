import { Compass } from "lucide-react";
import Button from "../../components/Button/Button";
import EmptyState from "../../components/EmptyState/EmptyState";
import "./NotFound.css";

export default function NotFound() {
  return (
    <div className="not-found">
      <EmptyState
        icon={Compass}
        title="Page not found"
        description="The page you are looking for does not exist."
        action={
          <Button variant="primary" to="/">
            Back to dashboard
          </Button>
        }
      />
    </div>
  );
}
