"use client";

import { useState } from "react";
import Icon from "./Icon";

/** A password, with a button that shows what was typed. `isNew`: one the person chooses now.
 * Edge would add a second button of its own (::-ms-reveal). */
export default function PasswordField({ isNew }: { isNew: boolean }) {
  const [shown, setShown] = useState(false);
  return (
    <label className="block text-left">
      <span className="mb-1.5 block text-xs font-medium text-muted-foreground">
        {isNew ? "Password (at least 8 characters)" : "Password"}
      </span>
      <span className="relative block">
        <input type={shown ? "text" : "password"} name="password" required minLength={isNew ? 8 : undefined} maxLength={128}
          autoComplete={isNew ? "new-password" : "current-password"} className="field h-10 pr-11 [&::-ms-reveal]:hidden" />
        <button type="button" onClick={() => setShown(!shown)} aria-label="Show password" aria-pressed={shown}
          className="absolute right-1 top-1/2 flex size-8 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:text-foreground">
          <Icon name={shown ? "hide" : "show"} />
        </button>
      </span>
    </label>
  );
}
