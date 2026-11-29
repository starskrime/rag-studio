import { notFound } from "next/navigation";
import { Gallery } from "./gallery";

export const dynamic = "force-dynamic";

export default function ComponentGalleryPage() {
  if (process.env.ENABLE_DEV_GALLERY !== "1") notFound();
  return <Gallery />;
}
