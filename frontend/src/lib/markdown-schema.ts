import { defaultSchema, type Options } from "rehype-sanitize";

/** The default allow-list plus the two classes remark-math puts on `code`, so sanitize can run before rehype-katex. */
export const markdownSchema: Options = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    code: [["className", /^language-./, "math-inline", "math-display"]],
  },
};
