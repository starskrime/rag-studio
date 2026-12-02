"use client";

import { useState } from "react";
import { SELECT } from "@/app/evaluations/field";
import { Button } from "@/components/ui/button";
import { exportUrl } from "@/lib/evaluation-results";

export function ExportMenu({ experimentId }: { experimentId: string }) {
  const [format, setFormat] = useState("csv");
  const [level, setLevel] = useState("aggregate");
  return (
    <>
      <select aria-label="Export format" className={SELECT} value={format} onChange={(e) => setFormat(e.target.value)}>
        <option value="csv">CSV</option><option value="json">JSON</option><option value="markdown">Markdown</option>
      </select>
      <select aria-label="Export level" className={SELECT} value={level} onChange={(e) => setLevel(e.target.value)}>
        <option value="aggregate">Aggregate</option><option value="cases">Cases</option>
      </select>
      <Button asChild variant="outline" className="max-md:h-10"><a href={exportUrl(experimentId, format, level)} download>Export</a></Button>
    </>
  );
}
