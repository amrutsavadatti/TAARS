import type { Chunk } from "../../api/documents";
import { EditableItem } from "../EditableItem/EditableItem";
import { CHUNK_FIELDS } from "../EditableItem/fields";
import { Pager } from "../Pager/Pager";
import { usePager } from "../Pager/usePager";

export function SectionList(props: {
  chunks: Chunk[];
  onChange: (id: string, values: object) => Promise<void>;
}) {
  const pager = usePager(props.chunks.length, 1);
  return (
    <>
      <ul className="items">
        {props.chunks.map((chunk, index) => (
          <EditableItem
            hidden={pager.hidden(index)}
            key={chunk.id}
            name={`section ${index + 1}`}
            item={chunk}
            fields={CHUNK_FIELDS}
            onChange={(values) => props.onChange(chunk.id, values)}
          >
            <div className="muted">{chunk.context}</div>
            {chunk.flags.length > 0 && (
              <p className="flag">
                Contains a {chunk.flags.join(" and a ")}. Visitors may be told it, so leave this
                section out if you don’t want that.
              </p>
            )}
            {chunk.content}
          </EditableItem>
        ))}
      </ul>
      <Pager pager={pager} />
    </>
  );
}
