"use client";

import { useState, type DragEvent } from "react";
import type { Resume } from "@/lib/api";

const MAX_MB = 10; // as MAX_FILE_SIZE_MB on the server

interface ResumeUploaderProps {
  file: File | null;
  /** The résumé from an earlier visit, used when no new file is chosen. */
  saved: Resume | null;
  onChange: (file: File) => void;
}

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function formatDay(iso: string): string {
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

function problemWith(file: File): string | null {
  if (file.type !== "application/pdf" && !/\.pdf$/i.test(file.name)) return "Please choose a PDF file.";
  if (file.size > MAX_MB * 1024 * 1024) return `This file has ${formatSize(file.size)}. The limit is ${MAX_MB} MB.`;
  return null;
}

/** Choose or drop a PDF. A label around a real file input, so the keyboard works by itself. */
export default function ResumeUploader({ file, saved, onChange }: ResumeUploaderProps) {
  const [dragging, setDragging] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const name = file?.name ?? saved?.file_name;
  const note = file ? formatSize(file.size) : saved && `Your résumé from ${formatDay(saved.created_at)}`;

  const take = (chosen: File | undefined) => {
    if (!chosen) return;
    const found = problemWith(chosen);
    setProblem(found);
    if (!found) onChange(chosen);
  };

  const onDrag = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault(); // or the browser opens the file instead
    if (event.type === "dragleave") {
      // Moving over a child isn't leaving.
      setDragging(event.currentTarget.contains(event.relatedTarget as Node | null));
      return;
    }
    setDragging(event.type === "dragover");
    if (event.type === "drop") take(event.dataTransfer.files[0]);
  };

  return (
    <div>
      <label onDragOver={onDrag} onDragLeave={onDrag} onDrop={onDrag}
        className={`relative block rounded-xl border-2 border-dashed p-8 text-center transition duration-300
          has-focus-visible:border-ring has-focus-visible:ring-3 has-focus-visible:ring-ring/50
          cursor-pointer
          ${dragging ? "scale-[1.02] border-primary bg-muted/50"
            : name ? "border-primary bg-card"
            : "border-border bg-card hover:border-primary/50 hover:bg-muted/20"}`}
      >
        <input type="file" accept=".pdf,application/pdf" className="sr-only"
          aria-label="Résumé (PDF)" aria-describedby="resume-help"
          onChange={(event) => {
            take(event.target.files?.[0]);
            event.target.value = ""; // choosing the same file again must count too
          }} />
        <span className="flex flex-col items-center gap-3">
          <span className={`w-16 h-16 rounded-xl flex items-center justify-center transition-colors duration-300 ${
            name ? "bg-foreground text-background" : dragging ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"
          }`}>
            <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={name ? 2 : 1.5} aria-hidden>
              <path strokeLinecap="round" strokeLinejoin="round" d={name
                ? "M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
                : "M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"} />
            </svg>
          </span>
          {name ? (
            <span>
              <span className="block text-sm font-semibold text-foreground break-all">{name}</span>
              <span id="resume-help" className="block text-xs text-muted-foreground mt-1">
                {note} · click or drop to replace
              </span>
            </span>
          ) : (
            <span>
              <span className="block text-sm font-medium text-foreground">
                Drop your résumé here or <span className="font-semibold underline">browse</span>
              </span>
              <span id="resume-help" className="block text-xs text-muted-foreground mt-1">PDF, up to {MAX_MB} MB</span>
            </span>
          )}
        </span>
      </label>
      {problem && <p role="alert" className="text-xs text-destructive mt-2">{problem}</p>}
    </div>
  );
}
