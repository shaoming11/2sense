import type { MDXComponents } from "mdx/types";

const components: MDXComponents = {
  table: (props) => (
    <div className="table-wrap">
      <table {...props} />
    </div>
  ),
  // external links open in a new tab; in-page anchors don't
  a: ({ href, ...props }) =>
    href?.startsWith("http") ? (
      <a href={href} target="_blank" rel="noopener noreferrer" {...props} />
    ) : (
      <a href={href} {...props} />
    ),
};

export function useMDXComponents(): MDXComponents {
  return components;
}
