"use client";

import { useRef, type ReactNode } from "react";
import { Dialog } from "@base-ui/react/dialog";
import Icon from "./Icon";
import Logo from "./Logo";

interface ModalProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}

/** A box over the page. The keyboard stays inside, and Escape closes it. */
export default function Modal({ open, title, onClose, children }: ModalProps) {
  const box = useRef<HTMLDivElement>(null);
  return (
    <Dialog.Root open={open} onOpenChange={(next) => !next && onClose()}>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm transition-opacity duration-200 data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <Dialog.Popup ref={box}
          // Not on a phone: the keyboard would cover half of the box.
          initialFocus={(input) => input === "touch" || box.current?.querySelector("input")}
          className="popover fixed left-1/2 top-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-3xl p-7 outline-none transition duration-200 data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0">
          <div className="mb-6 flex items-center gap-2.5">
            <Logo className="size-9 rounded-xl" />
            <Dialog.Title className="flex-1 font-extrabold tracking-tight text-foreground">{title}</Dialog.Title>
            <Dialog.Close aria-label="Close" className="flex size-9 items-center justify-center rounded-lg hover:bg-muted">
              <Icon name="close" />
            </Dialog.Close>
          </div>
          {/* Only there while the box is open, so nothing typed stays behind. */}
          {children}
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
