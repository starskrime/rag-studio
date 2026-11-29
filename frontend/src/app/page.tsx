import { redirect } from "next/navigation";
import { homeItem } from "@/lib/nav";

export default function Home() {
  redirect(homeItem.href);
}
