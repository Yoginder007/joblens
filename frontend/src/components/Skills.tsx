import Icon from "./Icon";

interface SkillsProps {
  names: string[];
  /** For matches: does the résumé have them? */
  found?: boolean;
  /** Show only so many, and say how many there are besides. */
  most?: number;
}

/** Skills as small labels: ✓ for those in the résumé, ✕ for those that aren't. */
export default function Skills({ names, found, most = Infinity }: SkillsProps) {
  if (!names.length) return null;
  return (
    <ul className="flex flex-wrap gap-1.5">
      {names.slice(0, most).map((name) => (
        <li key={name} className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ${
          found ? "bg-foreground text-background" : "bg-secondary text-secondary-foreground"}`}>
          {found !== undefined && <Icon name={found ? "check" : "close"} className="size-2.5" bold />}
          {name}
          {found !== undefined && <span className="sr-only">{found ? "(in your résumé)" : "(not in your résumé)"}</span>}
        </li>
      ))}
      {names.length > most && <li className="py-0.5 text-[11px] text-muted-foreground">+{names.length - most} more</li>}
    </ul>
  );
}
