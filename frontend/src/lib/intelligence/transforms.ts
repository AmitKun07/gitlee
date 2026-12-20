import type {
  InsightCategory,
  InsightItem,
  InsightSentiment,
  TrendComparisonItem,
} from "@/types/api/intelligence";

export const INSIGHT_CATEGORY_LABELS: Record<InsightCategory, string> = {
  consistency: "Consistency",
  github_activity: "GitHub Activity",
  leetcode_activity: "LeetCode Activity",
  problem_solving: "Problem Solving",
  development_trend: "Trends",
  platform_balance: "Platform Balance",
  improvement: "Improvements",
};

export const INSIGHT_SENTIMENT_LABELS: Record<InsightSentiment, string> = {
  strength: "Strength",
  observation: "Pattern",
  improvement: "Focus area",
};

export interface EvidenceEntry {
  key: string;
  label: string;
  value: string;
}

export function filterInsights(
  insights: InsightItem[],
  category: InsightCategory | "all",
  sentiment: InsightSentiment | "all" = "all",
): InsightItem[] {
  return insights.filter((item) => {
    if (category !== "all" && item.category !== category) {
      return false;
    }
    if (sentiment !== "all" && item.sentiment !== sentiment) {
      return false;
    }
    return true;
  });
}

export function formatEvidenceEntries(evidence: Record<string, unknown>): EvidenceEntry[] {
  return Object.entries(evidence).map(([key, raw]) => {
    const label = key.replace(/_/g, " ");
    let value: string;
    if (raw === null || raw === undefined) {
      value = "N/A";
    } else if (typeof raw === "boolean") {
      value = raw ? "Yes" : "No";
    } else if (typeof raw === "number") {
      value = Number.isInteger(raw) ? String(raw) : raw.toFixed(2);
    } else if (typeof raw === "string") {
      value = raw;
    } else {
      value = JSON.stringify(raw);
    }
    return { key, label, value };
  });
}

export function formatTrendDelta(item: TrendComparisonItem): string {
  if (!item.comparable || item.delta === null) {
    return "Insufficient prior coverage";
  }
  const sign = item.delta > 0 ? "+" : "";
  if (item.percentage_change !== null) {
    return `${sign}${item.delta} (${sign}${item.percentage_change}%)`;
  }
  return `${sign}${item.delta}`;
}
