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
