import { usePager } from "./usePager";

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
