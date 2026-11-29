import Link from "next/link";
import { EmptyState } from "@/components/empty-state";
import { Button } from "@/components/ui/button";
import { homeItem } from "@/lib/nav";

export default function NotFound() {
  return (
    <EmptyState
      title="Page not found"
      description="This page does not exist or has not been delivered yet."
      action={
        <Button asChild>
          <Link href={homeItem.href}>{homeItem.label}</Link>
        </Button>
      }
    />
  );
}
