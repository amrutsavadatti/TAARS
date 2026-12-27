import type { Fact } from "../../api/documents";
import { EditableItem } from "../EditableItem/EditableItem";
import { FACT_FIELDS } from "../EditableItem/fields";
import { Pager } from "../Pager/Pager";
import { usePager } from "../Pager/usePager";

function dates(fact: Fact) {
  if (!fact.start_date && !fact.end_date && !fact.is_current) return "";
  const end = fact.is_current ? "now" : (fact.end_date ?? "?");
  return `${fact.start_date ?? "?"} to ${end}`;
}

export function FactList(props: {
  facts: Fact[];
  onChange: (id: string, values: object) => Promise<void>;
}) {
  const pager = usePager(props.facts.length, 4);
  return (
    <>
      <ul className="items">
        {props.facts.map((fact, index) => (
          <EditableItem
            hidden={pager.hidden(index)}
            key={fact.id}
            name={fact.title}
            item={fact}
            fields={FACT_FIELDS}
            onChange={(values) => props.onChange(fact.id, values)}
          >
            <strong>{fact.title}</strong>
            {fact.organization && ` at ${fact.organization}`}
            <div className="muted">
              {[fact.kind, dates(fact), fact.skills.join(", ")].filter(Boolean).join(" · ")}
            </div>
            {fact.summary}
          </EditableItem>
        ))}
      </ul>
      <Pager pager={pager} />
    </>
  );
}
