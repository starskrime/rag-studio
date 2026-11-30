"use client";

import type { ReactNode } from "react";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMediaQuery, WIDE_QUERY } from "@/hooks/use-media-query";

export function SplitPane({
  left,
  right,
  tabLabels,
  showRight = false,
  leftSize = 50,
}: {
  left: ReactNode;
  right: ReactNode;
  tabLabels: [string, string];
  /** Medium widths open on the right tab when true (for example once an item is selected). */
  showRight?: boolean;
  /** Percent of the width the left pane opens with when wide. */
  leftSize?: number;
}) {
  const wide = useMediaQuery(WIDE_QUERY);
  const medium = useMediaQuery("(min-width:768px)");

  if (wide) {
    return (
      <ResizablePanelGroup orientation="horizontal" className="min-h-64 rounded-lg border border-line">
        <ResizablePanel defaultSize={`${leftSize}%`} minSize="20%" className="p-4">
          {left}
        </ResizablePanel>
        <ResizableHandle withHandle />
        <ResizablePanel defaultSize={`${100 - leftSize}%`} minSize="20%" className="p-4">
          {right}
        </ResizablePanel>
      </ResizablePanelGroup>
    );
  }
  if (medium) {
    return (
      <Tabs key={String(showRight)} defaultValue={showRight ? "right" : "left"}>
        <TabsList>
          <TabsTrigger value="left">{tabLabels[0]}</TabsTrigger>
          <TabsTrigger value="right">{tabLabels[1]}</TabsTrigger>
        </TabsList>
        <TabsContent value="left">{left}</TabsContent>
        <TabsContent value="right">{right}</TabsContent>
      </Tabs>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      {left}
      {right}
    </div>
  );
}
