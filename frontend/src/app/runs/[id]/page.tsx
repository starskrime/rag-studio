"use client";

import { useParams } from "next/navigation";
import { RunView } from "./run-view";

export default function RunPage() {
  return <RunView id={useParams<{ id: string }>().id} />;
}
