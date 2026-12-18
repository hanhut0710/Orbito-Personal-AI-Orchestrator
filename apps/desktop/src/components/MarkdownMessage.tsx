import type { ReactNode } from "react";

interface MarkdownMessageProps {
  content: string;
  tone?: "user" | "assistant";
}

/**
 * Render inline Markdown tokens (`**bold**`, `*italic*`, `` `code` ``) safely into React nodes.
 * Zero `dangerouslySetInnerHTML`, zero external dependencies.
 */
function renderInline(text: string, tone: "user" | "assistant", keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  const tokenRe = /(\*\*[^*\n]+?\*\*|`[^`\n]+?`|\*[^*\n]+?\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null = tokenRe.exec(text);
  let idx = 0;

  while (match !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const raw = match[0];
    if (raw.startsWith("**") && raw.endsWith("**")) {
      nodes.push(
        <strong key={`${keyPrefix}-b-${idx}`} className="font-semibold">
          {raw.slice(2, -2)}
        </strong>,
      );
    } else if (raw.startsWith("`") && raw.endsWith("`")) {
      nodes.push(
        <code
          key={`${keyPrefix}-c-${idx}`}
          className={`rounded px-1 py-0.5 font-mono text-[0.85em] ${
            tone === "user"
              ? "bg-indigo-500/40 text-white"
              : "bg-slate-200/80 text-slate-800"
          }`}
        >
          {raw.slice(1, -1)}
        </code>,
      );
    } else if (raw.startsWith("*") && raw.endsWith("*")) {
      nodes.push(
        <em key={`${keyPrefix}-i-${idx}`} className="italic">
          {raw.slice(1, -1)}
        </em>,
      );
    } else {
      nodes.push(raw);
    }
    lastIndex = match.index + raw.length;
    idx += 1;
    match = tokenRe.exec(text);
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

/**
 * Lightweight, XSS-safe pure-React Markdown renderer for AI chat bubbles.
 * Supports headings (#, ##, ###), bullet lists (-, *), numbered lists (1.),
 * paragraphs with line breaks, and inline **bold**, *italic*, and `code`.
 */
export function MarkdownMessage({ content, tone = "assistant" }: MarkdownMessageProps) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i] ?? "";
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Headings (#, ##, ###)
    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1]!.length;
      const headingText = headingMatch[2]!;
      const headingClass =
        level === 1
          ? "text-base font-bold"
          : level === 2
            ? "text-sm font-bold"
            : "text-sm font-semibold";
      blocks.push(
        <p key={`h-${i}`} className={headingClass}>
          {renderInline(headingText, tone, `h-${i}`)}
        </p>,
      );
      i += 1;
      continue;
    }

    // Bullet list (- item or * item)
    if (/^[-*]\s+/.test(trimmed)) {
      const items: string[] = [];
      const startIdx = i;
      while (i < lines.length) {
        const cur = (lines[i] ?? "").trim();
        const itemMatch = /^[-*]\s+(.+)$/.exec(cur);
        if (!itemMatch) break;
        items.push(itemMatch[1]!);
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${startIdx}`} className="list-disc space-y-1 pl-5">
          {items.map((item, idx) => (
            <li key={`ul-${startIdx}-${idx}`} className="break-words [overflow-wrap:anywhere]">
              {renderInline(item, tone, `ul-${startIdx}-${idx}`)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    // Numbered list (1. item)
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      const startIdx = i;
      while (i < lines.length) {
        const cur = (lines[i] ?? "").trim();
        const itemMatch = /^\d+\.\s+(.+)$/.exec(cur);
        if (!itemMatch) break;
        items.push(itemMatch[1]!);
        i += 1;
      }
      blocks.push(
        <ol key={`ol-${startIdx}`} className="list-decimal space-y-1 pl-5">
          {items.map((item, idx) => (
            <li key={`ol-${startIdx}-${idx}`} className="break-words [overflow-wrap:anywhere]">
              {renderInline(item, tone, `ol-${startIdx}-${idx}`)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    // Regular paragraph (merge consecutive non-empty plain lines)
    const paraLines: string[] = [];
    const startIdx = i;
    while (i < lines.length) {
      const cur = lines[i] ?? "";
      const curTrimmed = cur.trim();
      if (
        !curTrimmed ||
        /^(#{1,3})\s+/.test(curTrimmed) ||
        /^[-*]\s+/.test(curTrimmed) ||
        /^\d+\.\s+/.test(curTrimmed)
      ) {
        break;
      }
      paraLines.push(cur);
      i += 1;
    }
    blocks.push(
      <p key={`p-${startIdx}`} className="break-words [overflow-wrap:anywhere]">
        {paraLines.map((pLine, idx) => (
          <span key={`p-${startIdx}-${idx}`}>
            {idx > 0 && <br />}
            {renderInline(pLine, tone, `p-${startIdx}-${idx}`)}
          </span>
        ))}
      </p>,
    );
  }

  return <div className="space-y-1.5 leading-relaxed">{blocks}</div>;
}
