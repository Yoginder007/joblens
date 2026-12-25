"use client";

import { useEffect } from "react";

/**
 * On a slow phone the page can be seen for seconds before its scripts are there. React
 * doesn't know what somebody has typed or chosen until then, and its next change would
 * empty the fields. So it is told right away, as if it happened just now.
 *
 * For the outermost component, once.
 */
export function useEarlyInput(): void {
  useEffect(() => {
    const { set } = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!;
    // A field with suggestions opens its list: only right where somebody is typing.
    const fields = document.querySelectorAll<HTMLInputElement>(
      "input:is([type=text], [type=email], [type=file], [role=combobox]:focus)"
    );
    for (const field of fields) {
      const early = field.value;
      if (!early) continue;
      if (field.type === "file") {
        field.dispatchEvent(new Event("change", { bubbles: true }));
        continue;
      }
      field.value = ""; // React watches this way of setting a text …
      set!.call(field, early); // … but not this one, so the event is news to it
      field.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText" }));
    }
  }, []);
}
