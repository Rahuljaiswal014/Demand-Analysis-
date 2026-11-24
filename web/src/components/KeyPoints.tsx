import Markdown from "react-markdown";

/** The rule-based read-out (demand/insights.py). Markdown is rendered without raw HTML. */
export function KeyPoints({ markdown, title = "Key points" }: { markdown?: string | null; title?: string }) {
  if (!markdown) return null;
  return (
    <section className="rounded-xl border border-line bg-panel px-4 py-3">
      <div className="text-[0.95rem] font-semibold">{title}</div>
      <div className="text-[0.78rem] text-muted">computed from the figures on this page, no AI</div>
      <div className="prose-hm mt-1 text-[0.9rem]">
        <Markdown>{markdown}</Markdown>
      </div>
    </section>
  );
}

export function MarkdownText({ text }: { text: string }) {
  return (
    <div className="prose-hm">
      <Markdown>{text}</Markdown>
    </div>
  );
}
