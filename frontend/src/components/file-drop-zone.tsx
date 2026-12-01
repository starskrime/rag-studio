"use client";

import { FileUp } from "lucide-react";
import { useId, useState } from "react";
import { buttonVariants } from "@/components/ui/button";
import { ACCEPT } from "@/lib/documents";
import { cn } from "@/lib/utils";

/** Select-or-drop box (document files by default); the visible label is the drop target, the hidden input the keyboard path. */
export function FileDropZone({
  onFiles,
  disabled,
  accept = ACCEPT,
  multiple = true,
  hint = "PDF, DOCX, HTML or TXT",
}: {
  onFiles: (files: File[]) => void;
  disabled?: boolean;
  accept?: string;
  multiple?: boolean;
  hint?: string;
}) {
  const id = useId();
  const [dragging, setDragging] = useState(false);
  return (
    <>
      <input
        id={id}
        type="file"
        multiple={multiple}
        aria-label={multiple ? "Choose files" : "Choose file"}
        accept={accept}
        disabled={disabled}
        className="peer sr-only"
        onChange={(event) => {
          onFiles([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
      <label
        htmlFor={id}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          if (!disabled) onFiles([...event.dataTransfer.files]);
        }}
        className={cn(
          "flex cursor-pointer flex-col items-center gap-2 rounded-md border border-dashed border-line bg-panel px-6 py-8 text-center text-fg-2 peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-disabled:cursor-not-allowed peer-disabled:opacity-50",
          dragging && "border-brand bg-running-bg",
        )}
      >
        <FileUp aria-hidden="true" className="size-6 text-fg-muted" />
        <span>{dragging ? "Drop to add the files" : multiple ? "Drag files here, or" : "Drag a file here, or"}</span>
        <span className={cn(buttonVariants({ variant: "outline" }), "max-md:h-10")}>{multiple ? "Choose files" : "Choose file"}</span>
        <span className="text-meta text-fg-muted">{hint}</span>
      </label>
    </>
  );
}
