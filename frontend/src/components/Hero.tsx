import type { ReactNode } from "react";

/** The headline of a page. */
export default function Hero({ title, subtitle, children }: { title: ReactNode; subtitle: string; children?: ReactNode }) {
  return (
    <div className="mb-12 text-center motion-safe:animate-enter">
      <h1 className="mb-4 text-4xl font-semibold leading-tight tracking-tight text-foreground md:text-5xl">{title}</h1>
      <p className="mx-auto max-w-lg text-base leading-relaxed text-muted-foreground">{subtitle}</p>
      {children}
    </div>
  );
}
