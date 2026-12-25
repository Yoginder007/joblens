"use client";

import { memo, useId, type ReactNode } from "react";
import { Dialog } from "@base-ui/react/dialog";
import type { JobSummary } from "@/lib/api";
import Icon from "./Icon";
import JobDetails, { type JobDetailsProps } from "./JobDetails";

interface JobDrawerProps {
  /** The open job, or undefined while the drawer is closed. */
  id?: string;
  known?: JobSummary;
  onClose: () => void;
  children?: ReactNode;
}

/** The details of a job, sliding in over the list. */
export default function JobDrawer({ id, known, onClose, children }: JobDrawerProps) {
  const titleId = useId();
  return (
    <Dialog.Root open={!!id} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm transition-opacity duration-300 data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <Dialog.Popup aria-labelledby={titleId}
          className="fixed inset-y-0 right-0 z-50 w-full max-w-lg overflow-y-auto overscroll-contain border-l border-border bg-card outline-none transition-transform duration-300 ease-(--ease-enter) data-ending-style:translate-x-full data-starting-style:translate-x-full">
          <Dialog.Close aria-label="Close"
            className="absolute right-4 top-4 z-10 flex size-10 items-center justify-center rounded-md bg-muted text-foreground hover:bg-muted/80">
            <Icon name="close" />
          </Dialog.Close>
          <Content id={id} known={known} titleId={titleId}>{children}</Content>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** Stays as it is while the drawer slides out: by then, no job is open any more. */
const Content = memo(function Content({ id, ...rest }: Omit<JobDetailsProps, "id"> & { id?: string }) {
  return id ? <JobDetails id={id} {...rest} /> : null;
}, (_, next) => !next.id);
