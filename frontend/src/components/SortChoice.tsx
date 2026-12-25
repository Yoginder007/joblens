"use client";

import { changeAddress, type Sort } from "@/lib/address";
import Segments from "./Segments";

const SORTS = [
  { value: "date", label: "Newest" },
  { value: "relevance", label: "Best fit" },
] as const satisfies { value: Sort; label: string }[];

/** Only for a search with a keyword: without one, all jobs fit equally well. */
export default function SortChoice({ sort }: { sort: Sort }) {
  return <Segments label="Sort by" choices={SORTS} chosen={sort} onChoose={(next) => changeAddress({ sort: next, page: 1, job: undefined })} />;
}
