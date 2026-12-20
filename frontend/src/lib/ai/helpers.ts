import { ApiError, formatApiError } from "@/lib/api/errors";
import type { AnalyticsTargetTab } from "@/types/api/ai";

export const MAX_AI_INPUT_CHARS = 2000;

export const SUGGESTED_COACH_QUESTIONS: readonly string[] = [
  "Analyze my development consistency over the last 90 days.",
  "Am I improving at LeetCode and which difficulty should I focus on?",
  "Explain my GitHub contribution trends and repository activity.",
  "Am I balancing GitHub and LeetCode effectively?",
  "Give me a realistic 30-day improvement plan based on my metrics.",
  "Compare my current performance with the previous period.",
];

export interface SafeMarkdownBlock {
  type: "paragraph" | "list" | "code";
  lines: string[];
  language?: string;
}

export function parseSafeMarkdownBlocks(content: string): SafeMarkdownBlock[] {
  const normalized = content.replace(/\r\n/g, "\n").trim();
  if (!normalized) return [];

  const blocks: SafeMarkdownBlock[] = [];
  const rawLines = normalized.split("\n");
  let idx = 0;

  while (idx < rawLines.length) {
    const line = rawLines[idx];

    if (line.trim().startsWith("```")) {
      const language = line.trim().slice(3).trim() || undefined;
      const codeLines: string[] = [];
      idx += 1;
      while (idx < rawLines.length && !rawLines[idx].trim().startsWith("```")) {
        codeLines.push(rawLines[idx]);
        idx += 1;
      }
      idx += 1;
      blocks.push({ type: "code", lines: codeLines, language });
      continue;
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (idx < rawLines.length && /^\s*[-*]\s+/.test(rawLines[idx])) {
        items.push(rawLines[idx].replace(/^\s*[-*]\s+/, "").trim());
        idx += 1;
      }
      blocks.push({ type: "list", lines: items });
      continue;
    }

    if (!line.trim()) {
      idx += 1;
      continue;
    }

    const paraLines: string[] = [];
    while (
      idx < rawLines.length &&
      rawLines[idx].trim() &&
      !rawLines[idx].trim().startsWith("```") &&
      !/^\s*[-*]\s+/.test(rawLines[idx])
    ) {
      paraLines.push(rawLines[idx].trim());
      idx += 1;
    }
    blocks.push({ type: "paragraph", lines: [paraLines.join(" ")] });
  }

  return blocks;
}

export function getAnalyticsEvidenceHref(tab: AnalyticsTargetTab): string {
  return `/analytics?tab=${encodeURIComponent(tab)}`;
}

export function formatAICoachError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 503) {
      return error.message || "AI Coach is disabled or the configured provider is unavailable.";
    }
    if (error.status === 504) {
      return "The AI model request timed out. Try a shorter question or check provider load.";
    }
    if (error.status === 429) {
      return "AI Coach rate limit reached. Please wait briefly before sending another question.";
    }
    if (error.status === 502) {
      return "The AI model returned an invalid ungrounded payload that failed validation.";
    }
  }
  return formatApiError(error);
}
