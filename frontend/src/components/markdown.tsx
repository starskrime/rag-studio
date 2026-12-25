import "katex/dist/katex.min.css";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math-extended";
import { holdUnterminatedMath } from "@/lib/chat";
import { remarkCitations } from "@/lib/citations";
import { markdownSchema } from "@/lib/markdown-schema";
import { cn } from "@/lib/utils";

export type ChipInfo = { label: string };

type Props = {
  text: string;
  streaming: boolean;
  /** Source ids the server accepted (the `retrieval` event or the `citations` list); anything else is an invalid chip. */
  sources: Record<string, ChipInfo>;
  activeSource: string | null;
  onOpen: (sourceId: string) => void;
};

const CITE_HREF = /^#cite-(S\d+)$/;

export function Markdown({ text, streaming, sources, activeSource, onOpen }: Props) {
  return (
    <div className="min-w-0 break-words text-sm leading-relaxed [&_p]:my-2 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-x-auto [&_.katex-display]:overflow-x-auto">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: false }], remarkCitations]}
        rehypePlugins={[
          [rehypeSanitize, markdownSchema],
          [rehypeKatex, { trust: false, maxSize: 20, maxExpand: 1000 }],
        ]}
        disallowedElements={["img"]}
        components={{
          table: ({ children }) => (
            <div className="my-2 overflow-x-auto">
              <table className="border-collapse text-xs [&_td]:border [&_td]:border-line [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-line [&_th]:bg-raised [&_th]:px-2 [&_th]:py-1">{children}</table>
            </div>
          ),
          a: ({ href, children }) => {
            const id = CITE_HREF.exec(href ?? "")?.[1];
            if (!id) {
              // sanitize drops an unsafe href; what is left is plain text, not a dead link
              if (!href) return <span>{children}</span>;
              return (
                <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-brand underline">
                  {children}
                </a>
              );
            }
            const source = sources[id];
            if (!source) {
              return (
                <span title="Not one of the sources sent to the model" className="mx-0.5 rounded-sm border border-line bg-raised px-1 text-[10px] text-fg-muted">
                  {id} invalid
                </span>
              );
            }
            return (
              <button
                type="button"
                aria-label={source.label}
                aria-pressed={activeSource === id}
                onClick={() => onOpen(id)}
                className={cn("mx-0.5 rounded-sm border border-brand bg-running-bg px-1 text-[10px] text-code-key focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-brand", activeSource === id && "border-2")}
              >
                {id}
              </button>
            );
          },
        }}
      >
        {streaming ? holdUnterminatedMath(text) : text}
      </ReactMarkdown>
    </div>
  );
}
