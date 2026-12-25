"use client";

import { Menu } from "@base-ui/react/menu";
import { initials } from "@/lib/ui";
import type { Session } from "@/lib/session";

interface UserMenuProps {
  /** The signed-in account, or null for a guest. */
  account: Session | null;
  onLogin: () => void;
  onSignup: () => void;
  onSignOut: () => void;
}

/** Log-in buttons, or the account's menu. */
export default function UserMenu({ account, onLogin, onSignup, onSignOut }: UserMenuProps) {
  if (!account) {
    return (
      <div className="flex items-center gap-1 sm:gap-2 whitespace-nowrap">
        <button type="button" onClick={onLogin}
          className="px-3 py-2 rounded-xl text-xs font-semibold text-muted-foreground hover:text-foreground transition-colors">
          Log in
        </button>
        <button type="button" onClick={onSignup}
          className="px-4 py-2 rounded-xl text-xs font-bold bg-primary text-primary-foreground hover:bg-primary/90 transition-colors">
          Sign up
        </button>
      </div>
    );
  }

  return (
    <Menu.Root>
      <Menu.Trigger aria-label="Account menu"
        className="w-9 h-9 rounded-xl bg-primary flex items-center justify-center text-[11px] font-bold text-primary-foreground">
        {initials(account.fullName || account.email)}
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner align="end" sideOffset={8} className="z-50 outline-none">
          <Menu.Popup className="w-60 glass-popover rounded-2xl p-2 outline-none origin-[var(--transform-origin)] transition duration-150 data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0">
            <div className="px-3 py-2.5 border-b border-border mb-1">
              <p className="text-xs font-semibold text-foreground truncate">{account.fullName || "Your account"}</p>
              <p className="text-[11px] text-muted-foreground truncate">{account.email}</p>
            </div>
            <Menu.Item onClick={onSignOut}
              className="flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-foreground cursor-pointer outline-none data-highlighted:bg-muted">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden>
                <path strokeLinecap="round" strokeLinejoin="round" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
              </svg>
              Sign out
            </Menu.Item>
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}
