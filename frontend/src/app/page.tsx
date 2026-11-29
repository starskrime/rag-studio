import { redirect } from "next/navigation";
import { navItems } from "@/lib/nav";

export default function Home() {
  redirect(navItems.find((item) => item.enabled)!.href);
}
