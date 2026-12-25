"use client";

import { useId, useMemo, useState } from "react";
import { Combobox } from "@base-ui/react/combobox";
import { LABEL } from "./Choices";
import Icon from "./Icon";
import { OPTION, POPUP } from "./KeywordField";

interface Option {
  name: string;
  /** Other names people may type, in small letters. */
  also?: string[];
  jobs?: number;
}

interface PickManyProps {
  label: string;
  placeholder: string;
  options: Option[];
  chosen: string[];
  onChange: (chosen: string[]) => void;
  /** Take typed words that aren't on the list, too. The server knows more names than we show. */
  ownWords?: boolean;
  /** Said when nothing on the list fits. */
  nothing: string;
}

/** Several choices from a long list, with a field to search it. */
export default function PickMany({ label, placeholder, options, chosen, onChange, ownWords, nothing }: PickManyProps) {
  const id = useId();
  const [typed, setTyped] = useState("");
  const words = typed.trim();
  const listed = options.find((option) => namesOf(option).includes(words.toLowerCase()))?.name;
  const own = ownWords && words && !listed ? words : null;

  const known = useMemo(() => new Map(options.map((option) => [option.name, option])), [options]);
  const items = useMemo(() => [...known.keys(), ...(own ? [own] : [])], [known, own]);

  const change = (next: string[]) => {
    setTyped("");
    onChange(next);
  };

  return (
    <Combobox.Root multiple autoHighlight items={items} limit={50} value={chosen} onValueChange={change}
      inputValue={typed} onInputValueChange={setTyped}
      filter={(name, query) => name === own || namesOf(known.get(name)).some((n) => n.includes(query.trim().toLowerCase()))}
      onOpenChange={(open, { reason }) => {
        // Somebody who types a place and goes on to something else means that place.
        const meant = listed ?? own;
        if (!open && meant && (reason === "focus-out" || reason === "outside-press") && !chosen.includes(meant)) {
          change([...chosen, meant]);
        }
      }}>
      <label htmlFor={id} className={`${LABEL} mb-2`}>{label}</label>
      <Combobox.InputGroup
        className="flex min-h-11 w-full cursor-text items-center rounded-md border border-input px-2 py-1 transition-colors focus-within:border-foreground focus-within:ring-1 focus-within:ring-foreground">
        <Combobox.Chips className="flex w-full flex-wrap items-center gap-1.5" aria-label={chosen.length ? `${label}: chosen` : undefined}>
          {chosen.map((name) => (
            <Combobox.Chip key={name} aria-label={name}
              className="inline-flex items-center rounded-md bg-secondary pl-2.5 text-xs font-medium text-secondary-foreground outline-none focus-within:bg-primary focus-within:text-primary-foreground">
              {name}
              <Combobox.ChipRemove aria-label={`Remove ${name}`} className="flex size-7 items-center justify-center">
                <Icon name="close" className="size-3" />
              </Combobox.ChipRemove>
            </Combobox.Chip>
          ))}
          <Combobox.Input id={id} placeholder={chosen.length ? "" : placeholder} maxLength={200}
            className="h-8 min-w-24 flex-1 bg-transparent px-1 text-base text-foreground outline-none placeholder:text-muted-foreground md:text-sm" />
        </Combobox.Chips>
      </Combobox.InputGroup>

      <Combobox.Portal>
        <Combobox.Positioner sideOffset={6} className="z-40 outline-none">
          <Combobox.Popup className={POPUP.replace("empty:hidden data-empty:hidden ", "")}>
            <Combobox.Empty className="px-3 py-2 text-sm text-muted-foreground empty:hidden">{nothing}</Combobox.Empty>
            <Combobox.List>
              {(name: string) => (
                <Combobox.Item key={name} value={name} className={OPTION}>
                  <span className="truncate">{name === own ? `Look for “${name}”` : name}</span>
                  <Combobox.ItemIndicator><Icon name="check" className="size-3.5" bold /></Combobox.ItemIndicator>
                  <span className="ml-auto text-xs tabular-nums text-muted-foreground">{known.get(name)?.jobs}</span>
                </Combobox.Item>
              )}
            </Combobox.List>
          </Combobox.Popup>
        </Combobox.Positioner>
      </Combobox.Portal>
    </Combobox.Root>
  );
}

function namesOf(option?: Option): string[] {
  return option ? [option.name.toLowerCase(), ...(option.also ?? [])] : [];
}
