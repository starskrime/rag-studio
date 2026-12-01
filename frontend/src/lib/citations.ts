import type { Link, PhrasingContent, Root, RootContent, Text } from "mdast";

/** A marker is `[S1]`, a comma list `[S1, S2]`, or adjacent `[S1][S2]`; the backend `parse_citations` uses the same pattern. */
export const CITATION_RE = /\[(S\d+(?:\s*,\s*S\d+)*)\]/g;

/** Splits one text node into text and one link per cited id; code nodes carry no `text` children, so they are never touched. */
function split(node: Text): PhrasingContent[] {
  const out: PhrasingContent[] = [];
  let from = 0;
  for (const match of node.value.matchAll(CITATION_RE)) {
    if (match.index > from) out.push({ type: "text", value: node.value.slice(from, match.index) });
    for (const id of match[1].split(/\s*,\s*/)) {
      out.push({ type: "link", url: `#cite-${id}`, children: [{ type: "text", value: id }] } satisfies Link);
    }
    from = match.index + match[0].length;
  }
  if (from === 0) return [node];
  if (from < node.value.length) out.push({ type: "text", value: node.value.slice(from) });
  return out;
}

function walk(node: Root | RootContent) {
  if (!("children" in node) || node.type === "link") return;
  const children = node.children as RootContent[];
  node.children = children.flatMap((child): RootContent[] => (child.type === "text" ? split(child) : (walk(child), [child]))) as typeof node.children;
}

/** remark plugin: turns citation markers into links to `#cite-S<n>`; the `a` renderer decides chip or inert. */
export const remarkCitations = () => (tree: Root) => walk(tree);
