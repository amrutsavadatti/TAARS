import { useState } from "react";

/**
 * Pages through a list. Items off the page are hidden rather than removed, so
 * something half typed isn't lost by looking at the next page.
 */
export function usePager(total: number, size: number) {
  const [wanted, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(total / size));
  const page = Math.min(wanted, pages - 1);
  return {
    page,
    pages,
    setPage,
    hidden: (index: number) => Math.floor(index / size) !== page,
  };
}
