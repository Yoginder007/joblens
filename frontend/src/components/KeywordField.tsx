"use client";

import { useState } from "react";
import { Autocomplete } from "@base-ui/react/autocomplete";
import { LABEL } from "./Choices";
import Icon from "./Icon";

interface KeywordFieldProps {
  value: string;
  suggestions: string[];
  onChange: (value: string) => void;
}

/** Free words with suggestions. The text counts as soon as somebody presses Enter,
 * picks a suggestion, or goes on to something else. */
export default function KeywordField({ value, suggestions, onChange }: KeywordFieldProps) {
  const [typed, setTyped] = useState<string | null>(null); // null: nothing new
  const text = typed ?? value;

  const use = (next: string) => {
    setTyped(null);
    if (next.trim() !== value) onChange(next.trim());
  };

  return (
    // The name is that in the address: so Enter works even before the scripts are there.
    <Autocomplete.Root name="q" items={suggestions} limit={8} value={text}
      onValueChange={(next, { reason }) => (reason === "item-press" || reason === "clear-press" ? use(next) : setTyped(next))}>
      <form role="search" onSubmit={(event) => { event.preventDefault(); use(text); }}>
        <label>
          <span className={`${LABEL} mb-2`}>Keyword</span>
          <span className="relative block">
            <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Autocomplete.Input placeholder="Skill, title or company" enterKeyHint="search" maxLength={200}
              onBlur={() => typed !== null && use(typed)} className="field h-11 px-9" />
            <Autocomplete.Clear aria-label="Clear the keyword"
              className="absolute right-1.5 top-1/2 flex size-8 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:text-foreground">
              <Icon name="close" className="size-3.5" />
            </Autocomplete.Clear>
          </span>
        </label>
      </form>
      <Autocomplete.Portal>
        <Autocomplete.Positioner sideOffset={6} className="z-40 outline-none">
          <Autocomplete.Popup className={POPUP}>
            <Autocomplete.List>
              {(suggestion: string) => (
                <Autocomplete.Item key={suggestion} value={suggestion} className={OPTION}>{suggestion}</Autocomplete.Item>
              )}
            </Autocomplete.List>
          </Autocomplete.Popup>
        </Autocomplete.Positioner>
      </Autocomplete.Portal>
    </Autocomplete.Root>
  );
}

/** The look of an opened list, shared with PickMany. */
export const POPUP =
  "popover w-(--anchor-width) max-h-[min(18rem,var(--available-height))] overflow-y-auto overscroll-contain rounded-xl p-1.5 empty:hidden data-empty:hidden " +
  "origin-(--transform-origin) transition duration-150 data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0";
export const OPTION =
  "flex cursor-pointer select-none items-center gap-2 rounded-lg px-3 py-2 text-sm text-foreground outline-none data-highlighted:bg-muted";
