"use client";

import { Suspense, use } from "react";
import { DatasetView } from "./dataset-view";

// useSearchParams requires Suspense under the Next app router.
export default function DatasetPage({ params }: { params: Promise<{ datasetId: string }> }) {
  const { datasetId } = use(params);
  return (
    <Suspense>
      <DatasetView datasetId={datasetId} />
    </Suspense>
  );
}
