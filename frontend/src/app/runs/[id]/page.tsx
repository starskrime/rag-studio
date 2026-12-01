import { redirect } from "next/navigation";

// T07 links and bookmarks keep working; the explorer is the only run view.
export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  redirect(`/pipeline?run=${encodeURIComponent((await params).id)}`);
}
