import Link from "next/link";
import { Button } from "@/components/ui/button";
import { navItems } from "@/lib/nav";

export default function NotFound() {
  const home = navItems.find((item) => item.enabled)!;

  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title font-semibold">Page not found</h1>
      <p className="text-fg-2">This page does not exist or has not been delivered yet.</p>
      <Button asChild>
        <Link href={home.href}>{home.label}</Link>
      </Button>
    </div>
  );
}
