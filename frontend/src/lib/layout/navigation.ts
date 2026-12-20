export interface NavItem {
  label: string;
  href: string;
  group: "overview" | "developer" | "intelligence" | "system";
  description: string;
  iconKey:
    | "dashboard"
    | "profile"
    | "github"
    | "leetcode"
    | "activity"
    | "goals"
    | "analytics"
    | "insights"
    | "comparison"
    | "ai_coach"
    | "settings";
}

export const NAV_GROUP_LABELS: Record<NavItem["group"], string> = {
  overview: "Overview",
  developer: "Developer",
  intelligence: "Intelligence",
  system: "System",
};

export const APP_NAV_ITEMS: readonly NavItem[] = [
  {
    label: "Dashboard",
    href: "/",
    group: "overview",
    description: "Unified activity overview",
    iconKey: "dashboard",
  },
  {
    label: "Profile",
    href: "/profile",
    group: "developer",
    description: "Developer identity & linking",
    iconKey: "profile",
  },
  {
    label: "GitHub",
    href: "/github",
    group: "developer",
    description: "Repositories, contributions & events",
    iconKey: "github",
  },
  {
    label: "LeetCode",
    href: "/leetcode",
    group: "developer",
    description: "Difficulty & submissions",
    iconKey: "leetcode",
  },
  {
    label: "Unified Activity",
    href: "/activity",
    group: "developer",
    description: "Contribution calendar & daily log",
    iconKey: "activity",
  },
  {
    label: "Goals",
    href: "/goals",
    group: "developer",
    description: "Targets, progress & milestones",
    iconKey: "goals",
  },
  {
    label: "Analytics",
    href: "/analytics",
    group: "intelligence",
    description: "Consistency, trends & metrics",
    iconKey: "analytics",
  },
  {
    label: "Insights",
    href: "/insights",
    group: "intelligence",
    description: "Evidence-backed patterns",
    iconKey: "insights",
  },
  {
    label: "Comparison",
    href: "/compare",
    group: "intelligence",
    description: "Two-developer benchmarking",
    iconKey: "comparison",
  },
  {
    label: "AI Coach",
    href: "/ai-coach",
    group: "intelligence",
    description: "Grounded Q&A & coaching",
    iconKey: "ai_coach",
  },
  {
    label: "Settings",
    href: "/settings",
    group: "system",
    description: "Browser session & workspace",
    iconKey: "settings",
  },
];

export const ROUTE_TITLES: Record<string, string> = {
  "/": "WORKSPACE / OVERVIEW",
  "/profile": "WORKSPACE / PROFILE",
  "/github": "WORKSPACE / GITHUB",
  "/leetcode": "WORKSPACE / LEETCODE",
  "/activity": "WORKSPACE / ACTIVITY",
  "/goals": "WORKSPACE / GOALS",
  "/analytics": "WORKSPACE / ANALYTICS",
  "/insights": "WORKSPACE / INSIGHTS",
  "/compare": "WORKSPACE / COMPARISON",
  "/ai-coach": "WORKSPACE / AI COACH",
  "/settings": "WORKSPACE / SETTINGS",
};

export function getRouteBreadcrumb(pathname: string): string {
  return ROUTE_TITLES[pathname] ?? "WORKSPACE / GITLEE";
}
