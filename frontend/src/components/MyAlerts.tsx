"use client";

import { useSession, type Session } from "@/lib/session";
import AlertList, { useAlerts } from "./AlertList";
import Modal from "./Modal";

/** "My alerts" from the account menu. */
export default function MyAlerts({ open, onClose }: { open: boolean; onClose: () => void }) {
  const session = useSession();
  return (
    <Modal open={open && !!session} title="My alerts" onClose={onClose}>
      {session && <Alerts login={session} />}
    </Modal>
  );
}

function Alerts({ login }: { login: Session }) {
  return <AlertList login={login} alerts={useAlerts(login.token)} />;
}
