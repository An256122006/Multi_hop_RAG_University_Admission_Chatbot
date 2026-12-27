"use client";

import React from "react";
import type { CitationItem } from "@/lib/types";

interface AnswerMarkdownProps {
  content: string;
  citations?: CitationItem[];
  onSelectCitation?: (citation: CitationItem) => void;
  isStreaming?: boolean;
  compact?: boolean;
}

type ListItem = {
  num?: number;
  text: string;
  children?: string[];
};

type Block =
  | { type: "heading"; level: number; text: string }
  | { type: "paragraph"; text: string }
  | { type: "ul"; items: ListItem[] }
  | { type: "ol"; items: ListItem[] }
  | { type: "blockquote"; lines: string[] }
  | { type: "table"; headers: string[]; rows: string[][] }
  | { type: "code"; lang: string; code: string }
  | { type: "hr" };

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return false;
  const cells = trimmed
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim());
  return cells.length >= 2 && cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim());
}

function parseBlocks(raw: string): Block[] {
  const lines = raw.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed || /^\[Tóm tắt bảng\s*[—–-]/.test(trimmed)) {
      i++;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith("```")) {
      const lang = trimmed.slice(3).trim();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      blocks.push({ type: "code", lang, code: codeLines.join("\n") });
      continue;
    }

    // Horizontal rule
    if (/^(?:---+|\*\*\*+|___+)$/.test(trimmed)) {
      blocks.push({ type: "hr" });
      i++;
      continue;
    }

    // Heading (# .. ####)
    const hMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (hMatch) {
      blocks.push({ type: "heading", level: hMatch[1].length, text: hMatch[2].trim() });
      i++;
      continue;
    }

    // Markdown table
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      const headers = splitTableRow(trimmed);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().includes("|") && !lines[i].trim().startsWith("#")) {
        rows.push(splitTableRow(lines[i]));
        i++;
      }
      blocks.push({ type: "table", headers, rows });
      continue;
    }

    // Blockquote
    if (trimmed.startsWith(">")) {
      const bqLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        bqLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      blocks.push({ type: "blockquote", lines: bqLines });
      continue;
    }

    // Unordered list (-, *, •) with nested indented sub-items
    if (/^(?:[-*•])\s+/.test(trimmed)) {
      const items: ListItem[] = [];
      while (i < lines.length && /^(?:[-*•])\s+/.test(lines[i].trim())) {
        let itemText = lines[i].trim().replace(/^(?:[-*•])\s+/, "");
        const children: string[] = [];
        i++;
        while (i < lines.length && /^\s{2,}/.test(lines[i]) && lines[i].trim()) {
          const sub = lines[i].trim();
          if (/^(?:[-*•]|\d+[.)])\s+/.test(sub)) {
            children.push(sub.replace(/^(?:[-*•]|\d+[.)])\s+/, ""));
          } else {
            itemText += " " + sub;
          }
          i++;
        }
        items.push({ text: itemText, children: children.length ? children : undefined });
      }
      blocks.push({ type: "ul", items });
      continue;
    }

    // Ordered list (1. , 2) ) preserving actual item numbers & nested indented sub-items
    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items: ListItem[] = [];
      while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
        const m = lines[i].trim().match(/^(\d+)[.)]\s+(.+)$/);
        const num = m ? Number(m[1]) : items.length + 1;
        let itemText = m ? m[2] : lines[i].trim().replace(/^\d+[.)]\s+/, "");
        const children: string[] = [];
        i++;
        while (i < lines.length && /^\s{2,}/.test(lines[i]) && lines[i].trim()) {
          const sub = lines[i].trim();
          if (/^(?:[-*•]|\d+[.)])\s+/.test(sub)) {
            children.push(sub.replace(/^(?:[-*•]|\d+[.)])\s+/, ""));
          } else {
            itemText += " " + sub;
          }
          i++;
        }
        items.push({ num, text: itemText, children: children.length ? children : undefined });
      }
      blocks.push({ type: "ol", items });
      continue;
    }

    // Regular paragraph (merge consecutive plain text lines)
    const pLines: string[] = [trimmed];
    i++;
    while (i < lines.length) {
      const next = lines[i].trim();
      if (
        !next ||
        next.startsWith("#") ||
        next.startsWith(">") ||
        next.startsWith("```") ||
        /^(?:[-*•]|\d+[.)])\s+/.test(next) ||
        /^(?:---+|\*\*\*+|___+)$/.test(next) ||
        (next.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
      ) {
        break;
      }
      pLines.push(next);
      i++;
    }
    blocks.push({ type: "paragraph", text: pLines.join(" ") });
  }

  return blocks;
}

const INLINE_TOKEN_RE =
  /(\[C\d+\]|`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*|\[[^\]]+\]\(https?:\/\/[^)\s]+\))/g;

export default function AnswerMarkdown({
  content,
  citations = [],
  onSelectCitation,
  isStreaming = false,
  compact = false,
}: AnswerMarkdownProps) {
  const byId = new Map(citations.map((c) => [c.citation_id, c]));
  const indexById = new Map(citations.map((c, idx) => [c.citation_id, idx + 1]));

  const renderInline = (text: string): React.ReactNode => {
    const parts = text.split(INLINE_TOKEN_RE);
    return parts.map((part, idx) => {
      if (!part) return null;

      // Interactive Citation badge [C1] -> crisp numbered pill
      const citeMatch = part.match(/^\[(C\d+)\]$/);
      if (citeMatch) {
        const cid = citeMatch[1];
        const found = byId.get(cid);
        const num = indexById.get(cid);
        if (found) {
          return (
            <button
              key={idx}
              type="button"
              onClick={() => onSelectCitation?.(found)}
              title={`${found.doc_title} — ${found.section_hierarchy} (Trang ${found.page_number})`}
              className="mx-0.5 inline-flex h-[19px] min-w-[20px] -translate-y-[1px] items-center justify-center rounded-full border border-[#e7be95] bg-[#fff1df] px-1.5 align-middle font-mono text-[10.5px] font-bold text-[#8d3f1c] transition hover:border-[#253248] hover:bg-[#253248] hover:text-white"
            >
              {num ?? cid}
            </button>
          );
        }
        return null;
      }

      // Inline code `...`
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        return (
          <code
            key={idx}
            className="mx-0.5 inline break-words whitespace-pre-wrap rounded-md border border-[#eadfce] bg-[#f7f1e7] px-1.5 py-0.5 font-mono text-[0.85em] font-semibold text-[#843e20]"
          >
            {part.slice(1, -1)}
          </code>
        );
      }

      // Bold **...**
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return (
          <strong key={idx} className="font-bold text-[#1d283a]">
            {renderInline(part.slice(2, -2))}
          </strong>
        );
      }

      // Italic *...*
      if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
        return (
          <em key={idx} className="italic text-[#4b5565]">
            {part.slice(1, -1)}
          </em>
        );
      }

      // Markdown external link [text](https://...)
      const linkMatch = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);
      if (linkMatch) {
        return (
          <a
            key={idx}
            href={linkMatch[2]}
            target="_blank"
            rel="noreferrer"
            className="font-semibold text-[#9a4524] underline decoration-[#e2b692] underline-offset-2 transition hover:text-[#202a3a]"
          >
            {linkMatch[1]}
          </a>
        );
      }

      return <React.Fragment key={idx}>{part}</React.Fragment>;
    });
  };

  const blocks = parseBlocks(content);
  const bodyTextCls = compact
    ? "text-[13.5px] leading-[1.7] text-[#333d4f]"
    : "text-[15px] leading-[1.78] text-[#2b3547]";

  return (
    <div className={compact ? "space-y-2.5" : "space-y-3.5"}>
      {blocks.map((block, idx) => {
        const isLast = idx === blocks.length - 1;
        const cursor =
          isStreaming && isLast ? (
            <span
              aria-hidden="true"
              className="ml-1 inline-block h-4 w-[2px] animate-pulse rounded-full bg-[#9a4524] align-middle"
            />
          ) : null;

        switch (block.type) {
          case "heading":
            if (block.level <= 2) {
              return (
                <h3
                  key={idx}
                  className="mt-5 border-b border-[#efe9df] pb-1.5 text-[16px] font-extrabold tracking-tight text-[#1d283a] first:mt-0"
                >
                  {renderInline(block.text)}
                  {cursor}
                </h3>
              );
            }
            return (
              <h4
                key={idx}
                className="mt-4 flex items-center gap-2 text-[14.5px] font-bold text-[#1d283a] first:mt-0"
              >
                <span className="inline-block h-4 w-1 shrink-0 rounded-full bg-[#e8a679]" />
                <span>
                  {renderInline(block.text)}
                  {cursor}
                </span>
              </h4>
            );

          case "paragraph":
            return (
              <p key={idx} className={bodyTextCls}>
                {renderInline(block.text)}
                {cursor}
              </p>
            );

          case "blockquote":
            return (
              <div
                key={idx}
                className="rounded-xl border border-[#eedbc0] border-l-[3.5px] border-l-[#d9844e] bg-[#fffaf2] px-4 py-3 text-[13.5px] leading-relaxed text-[#4f4335]"
              >
                {block.lines.map((line, lIdx) => (
                  <p key={lIdx} className={lIdx > 0 ? "mt-1.5" : ""}>
                    {renderInline(line)}
                    {isLast && lIdx === block.lines.length - 1 ? cursor : null}
                  </p>
                ))}
              </div>
            );

          case "ul":
            return (
              <ul key={idx} className={`space-y-2 ${bodyTextCls}`}>
                {block.items.map((item, iIdx) => (
                  <li key={iIdx} className="flex items-start gap-2.5">
                    <span className="mt-[10px] size-1.5 shrink-0 rounded-full bg-[#c96e3d]" />
                    <div className="min-w-0 flex-1">
                      <span>
                        {renderInline(item.text)}
                        {isLast && iIdx === block.items.length - 1 && !item.children?.length
                          ? cursor
                          : null}
                      </span>
                      {item.children && item.children.length > 0 && (
                        <ul className="mt-1.5 space-y-1.5 pl-1 text-[0.95em] text-[#414c5e]">
                          {item.children.map((sub, sIdx) => (
                            <li key={sIdx} className="flex items-start gap-2">
                              <span className="mt-[9px] h-[5px] w-[5px] shrink-0 rounded-full border border-[#c96e3d]" />
                              <span className="min-w-0 flex-1">
                                {renderInline(sub)}
                                {isLast &&
                                iIdx === block.items.length - 1 &&
                                sIdx === item.children!.length - 1
                                  ? cursor
                                  : null}
                              </span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            );

          case "ol":
            return (
              <ol key={idx} className={`space-y-2.5 ${bodyTextCls}`}>
                {block.items.map((item, iIdx) => (
                  <li key={iIdx} className="flex items-start gap-2.5">
                    <span className="mt-[3px] grid size-5 shrink-0 place-items-center rounded-full bg-[#fff0dd] font-mono text-[11px] font-extrabold text-[#8d3f1c]">
                      {item.num ?? iIdx + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <span>
                        {renderInline(item.text)}
                        {isLast && iIdx === block.items.length - 1 && !item.children?.length
                          ? cursor
                          : null}
                      </span>
                      {item.children && item.children.length > 0 && (
                        <ul className="mt-1.5 space-y-1.5 pl-1 text-[0.95em] text-[#414c5e]">
                          {item.children.map((sub, sIdx) => (
                            <li key={sIdx} className="flex items-start gap-2">
                              <span className="mt-[9px] h-[5px] w-[5px] shrink-0 rounded-full bg-[#d89872]" />
                              <span className="min-w-0 flex-1">
                                {renderInline(sub)}
                                {isLast &&
                                iIdx === block.items.length - 1 &&
                                sIdx === item.children!.length - 1
                                  ? cursor
                                  : null}
                              </span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            );

          case "table":
            if (block.rows.length === 0) return null;
            return (
              <div
                key={idx}
                className="my-2 max-w-full overflow-x-auto rounded-xl border border-[#e6dfd3] bg-white shadow-[0_1px_4px_#32230a05]"
              >
                <table className="w-full border-collapse text-left text-[12.5px]">
                  <thead className="bg-[#f8f3ea] text-[11.5px] font-bold text-[#222c3d]">
                    <tr>
                      {block.headers.map((h, hIdx) => (
                        <th
                          key={hIdx}
                          className="border-b border-[#e6dfd3] px-3 py-2 align-bottom leading-snug"
                        >
                          {renderInline(h)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#f0ebe2] text-[#333d4f]">
                    {block.rows.map((row, rIdx) => (
                      <tr key={rIdx} className="transition hover:bg-[#fffaf3]">
                        {block.headers.map((_, cIdx) => (
                          <td
                            key={cIdx}
                            className={`px-3 py-2 align-top leading-snug ${
                              cIdx === 0 ? "font-semibold text-[#202a3a]" : ""
                            }`}
                          >
                            {renderInline(row[cIdx] ?? "")}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );

          case "code":
            return (
              <pre
                key={idx}
                className="overflow-x-auto rounded-xl bg-[#1d283a] p-3.5 font-mono text-xs leading-relaxed text-[#f1f5f9]"
              >
                <code>{block.code}</code>
              </pre>
            );

          case "hr":
            return <hr key={idx} className="my-3 border-[#ece6dc]" />;

          default:
            return null;
        }
      })}
    </div>
  );
}
