import type { Detail } from "../../api/documents";

/** What was taken out of the file for privacy. */
export function RemovedDetails({ removed }: { removed: Detail["removed"] }) {
  if (removed.length === 0) return null;
  return (
    <details className="removed">
      <summary>Private details were removed ({removed.length})</summary>
      <p className="muted">
        Your pay, age, health and marital status are never stored or shown to visitors. Your file is
        unchanged. If something else was taken out, type it back into its section.
      </p>
      <ul>
        {removed.map(({ category, place }, index) => (
          <li key={index}>
            {category} under “{place}”
          </li>
        ))}
      </ul>
    </details>
  );
}
