import { Suspense } from "react";
import { Overview } from "./overview";

// useSelectedKb reads the URL, which Next requires to sit under Suspense.
export default function OverviewPage() {
  return (
    <Suspense>
      <Overview />
    </Suspense>
  );
}
