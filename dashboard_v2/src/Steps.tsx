// Small pieces that keep each screen to one short thing at a time.
import { useState } from "react";

/** A row of choices, one of which is on screen. */
export function Tabs<T extends string>(props: {
  label: string;
  tabs: { id: T; name: string }[];
  current: T;
  onChange: (id: T) => void;
}) {
  return (
    <nav className="tabs" aria-label={props.label}>
      {props.tabs.map((tab) => (
        <button
          type="button"
          key={tab.id}
          aria-current={tab.id === props.current ? "page" : undefined}
          onClick={() => props.onChange(tab.id)}
        >
          {tab.name}
        </button>
      ))}
    </nav>
  );
}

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

export function Pager({ pager }: { pager: ReturnType<typeof usePager> }) {
  const { page, pages, setPage } = pager;
  if (pages < 2) return null;
  return (
    <div className="pager">
      <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
      <span>Page {page + 1} of {pages}</span>
      <button type="button" disabled={page === pages - 1} onClick={() => setPage(page + 1)}>Next</button>
    </div>
  );
}
