import type { Link } from "../../api/documents";
import { EditableItem, type FieldSpec } from "../EditableItem/EditableItem";
import { Pager } from "../Pager/Pager";
import { usePager } from "../Pager/usePager";

const LINK_FIELDS: FieldSpec[] = [{ name: "url", label: "Web address" }];

export function LinkList(props: {
  links: Link[];
  onChange: (id: string, values: object) => Promise<void>;
}) {
  const pager = usePager(props.links.length, 6);
  return (
    <>
      <ul className="items">
        {props.links.map((link, index) => (
          <EditableItem
            hidden={pager.hidden(index)}
            key={link.id}
            name={`link ${link.url}`}
            item={link}
            fields={LINK_FIELDS}
            onChange={(values) => props.onChange(link.id, values)}
          >
            <strong>{link.text}</strong> {link.url}
          </EditableItem>
        ))}
      </ul>
      <Pager pager={pager} />
    </>
  );
}
