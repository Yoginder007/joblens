"use client";

import { Menu } from "@base-ui/react/menu";
import type { Session } from "@/lib/session";
import { initials } from "@/lib/ui";
import Icon, { type IconName } from "./Icon";
import { Button } from "./ui/button";

interface UserMenuProps {
  /** The signed-in account, or null for a guest. */
  account: Session | null;
  onLogin: () => void;
  onSignup: () => void;
  /** Missing when this server can't send alerts. */
  onAlerts?: () => void;
  onSignOut: () => void;
  onDelete: () => void;
}

/** Log-in buttons, or the account's menu. */
export default function UserMenu({ account, onLogin, onSignup, onAlerts, onSignOut, onDelete }: UserMenuProps) {
  if (!account) {
    return (
      <div className="flex items-center gap-1 sm:gap-2">
        <Button variant="ghost" size="lg" className="text-muted-foreground" onClick={onLogin}>Log in</Button>
        <Button size="lg" className="px-3.5 font-semibold" onClick={onSignup}>Sign up</Button>
      </div>
    );
  }
  const letters = initials(account.fullName || account.email);
  return (
    <Menu.Root>
      {/* The name holds what can be seen, too: some people tell their computer what to press. */}
      <Menu.Trigger aria-label={`${letters}, account menu`}
        className="flex size-9 items-center justify-center rounded-xl bg-primary text-[11px] font-bold text-primary-foreground">
        {letters}
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner align="end" sideOffset={8} className="z-50 outline-none">
          <Menu.Popup className="popover w-60 origin-(--transform-origin) rounded-2xl p-2 outline-none transition duration-150 data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0">
            <div className="mb-1 border-b border-border px-3 py-2.5">
              <p className="truncate text-xs font-semibold text-foreground">{account.fullName || "Your account"}</p>
              <p className="truncate text-xs text-muted-foreground">{account.email}</p>
            </div>
            {onAlerts && <Item icon="bell" label="My alerts" onClick={onAlerts} />}
            <Item icon="signOut" label="Sign out" onClick={onSignOut} />
            <Item icon="trash" label="Delete account" onClick={onDelete} />
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}

function Item({ icon, label, onClick }: { icon: IconName; label: string; onClick: () => void }) {
  return (
    <Menu.Item onClick={onClick}
      className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-foreground outline-none data-highlighted:bg-muted">
      <Icon name={icon} /> {label}
    </Menu.Item>
  );
}
