"use client";

import { useState } from "react";
import { useMatch } from "@/lib/useMatchFlow";
import Modal from "./Modal";
import { Button } from "./ui/button";

/** The last question before an account, or the visit of a guest, is deleted. */
export default function DeleteData({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Modal open={open} title="Delete everything?" onClose={onClose}>
      <Question onClose={onClose} />
    </Modal>
  );
}

function Question({ onClose }: { onClose: () => void }) {
  const { account, erase } = useMatch();
  const [state, setState] = useState<{ busy?: boolean; done?: boolean; error?: string }>({});

  const act = async () => {
    setState({ busy: true });
    try {
      await erase();
      setState({ done: true });
    } catch (e) {
      setState({ error: e instanceof Error ? e.message : "Something went wrong" });
    }
  };

  return (
    <>
      <p role="status" className="text-sm text-foreground">
        {state.done ? "Done. We have deleted everything about you."
          : account ? `The account ${account.email}, with its résumés, matches and alerts, will be gone for good.`
          : "Your name, email address, résumés and alerts will be gone for good."}
      </p>
      {state.error && <p role="alert" className="mt-3 text-sm text-destructive">{state.error}</p>}
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="outline" size="lg" onClick={onClose}>{state.done ? "Close" : "Keep it"}</Button>
        {!state.done && (
          <Button variant="destructive" size="lg" disabled={state.busy} onClick={act}>
            {state.busy ? "Deleting…" : "Delete everything"}
          </Button>
        )}
      </div>
    </>
  );
}
