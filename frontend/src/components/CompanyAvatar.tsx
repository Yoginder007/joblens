"use client";

import { useState } from "react";
import { companyLogo, initials } from "@/lib/ui";

/** The company's icon, or its initials until the icon has loaded, or when there is none. */
export default function CompanyAvatar({ name, className = "size-9 text-xs" }: { name: string; className?: string }) {
  const logo = companyLogo(name);
  const [loaded, setLoaded] = useState(false);

  return (
    <div aria-hidden className={`relative flex shrink-0 items-center justify-center overflow-hidden rounded-md border border-border ${
      loaded ? "bg-white" : "bg-muted"} ${className}`}>
      {!loaded && <span className="font-semibold text-foreground">{initials(name)}</span>}
      {logo && (
        // eslint-disable-next-line @next/next/no-img-element -- tiny, and from another host
        <img src={logo} alt="" loading="lazy" referrerPolicy="no-referrer" onLoad={() => setLoaded(true)}
          className={`absolute inset-0 size-full object-contain p-1.5 transition-opacity duration-200 ${loaded ? "" : "opacity-0"}`} />
      )}
    </div>
  );
}
