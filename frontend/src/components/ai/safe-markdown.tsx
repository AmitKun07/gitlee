"use client";

import { parseSafeMarkdownBlocks } from "@/lib/ai/helpers";

export function SafeMarkdown({ content }: { content: string }) {
  const blocks = parseSafeMarkdownBlocks(content);
  if (blocks.length === 0) {
    return null;
  }

  return (
    <div style={{ display: "grid", gap: 8, fontSize: 13, lineHeight: 1.55 }}>
      {blocks.map((block, idx) => {
        if (block.type === "code") {
          return (
            <pre
              key={idx}
              style={{
                margin: 0,
                padding: "10px 12px",
                borderRadius: 8,
                background: "var(--surface)",
                border: "1px solid var(--border)",
                overflowX: "auto",
                fontSize: 12,
              }}
            >
              <code>{block.lines.join("\n")}</code>
            </pre>
          );
        }
        if (block.type === "list") {
          return (
            <ul key={idx} style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 4 }}>
              {block.lines.map((item, li) => (
                <li key={li}>{item}</li>
              ))}
            </ul>
          );
        }
        return (
          <p key={idx} style={{ margin: 0, color: "var(--text)" }}>
            {block.lines.join(" ")}
          </p>
        );
      })}
    </div>
  );
}
