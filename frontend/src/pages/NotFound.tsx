import { Compass } from "lucide-react";
import { useNavigate } from "react-router";

import { Button, EmptyState } from "../components/ui";

export function NotFoundPage() {
  const navigate = useNavigate();
  return (
    <EmptyState
      icon={<Compass className="size-5" />}
      title="Page not found"
      action={<Button onClick={() => navigate("/")}>Go to the dashboard</Button>}
    >
      The page you are looking for does not exist.
    </EmptyState>
  );
}
