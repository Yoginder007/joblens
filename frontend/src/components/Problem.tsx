"use client";

import Icon from "./Icon";
import { Button } from "./ui/button";

interface ProblemProps {
  message: string;
  onRetry?: () => void;
  onClose?: () => void;
  /** Something the person has just started has failed: bring the message into view. */
  scrollTo?: boolean;
}

/** Tells what went wrong, and offers the way on. */
export default function Problem({ message, onRetry, onClose, scrollTo }: ProblemProps) {
  return (
    <div role="alert" ref={scrollTo ? intoView : undefined}
      className="mb-6 flex items-center gap-3 rounded-lg border border-destructive/20 bg-destructive/10 px-4 py-3 text-sm text-destructive">
      <Icon name="warning" />
      <span className="flex-1 font-medium">{message}</span>
      {onRetry && <Button variant="outline" onClick={onRetry} className="text-foreground">Try again</Button>}
      {onClose && (
        <button type="button" onClick={onClose} aria-label="Close this message" className="flex size-7 items-center justify-center hover:opacity-70">
          <Icon name="close" />
        </button>
      )}
    </div>
  );
}

function intoView(box: HTMLDivElement | null): void {
  box?.scrollIntoView({ block: "center" });
}
