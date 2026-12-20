"use client";

import {
  Activity,
  BarChart3,
  Bot,
  CalendarDays,
  Code2,
  GitBranch,
  GitCompareArrows,
  LayoutDashboard,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Sparkles,
  Sun,
  Target,
  User,
  X,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  APP_NAV_ITEMS,
  getRouteBreadcrumb,
  NAV_GROUP_LABELS,
  type NavItem,
} from "@/lib/layout/navigation";

const ICON_MAP: Record<NavItem["iconKey"], typeof LayoutDashboard> = {
  dashboard: LayoutDashboard,
  profile: User,
  github: GitBranch,
  leetcode: Code2,
  activity: CalendarDays,
  goals: Target,
  analytics: BarChart3,
  insights: Sparkles,
  comparison: GitCompareArrows,
  ai_coach: Bot,
  settings: Settings,
};

const GROUPS_ORDER: NavItem["group"][] = ["overview", "developer", "intelligence", "system"];

export interface AppShellProps {
  children: React.ReactNode;
  implementedHrefs?: readonly string[];
  sessionLabel?: string;
  sessionActive?: boolean;
}

export function AppShell({
  children,
  implementedHrefs,
  sessionLabel = "ANON SESSION",
  sessionActive = true,
}: AppShellProps) {
  const pathname = usePathname();
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const storedTheme = window.localStorage.getItem("gitlee:theme");
    const initial = storedTheme === "light" ? "light" : "dark";
    setTheme(initial);
    document.documentElement.setAttribute("data-theme", initial);

    const storedCollapsed = window.localStorage.getItem("gitlee:sidebar_collapsed");
    if (storedCollapsed === "true") {
      setCollapsed(true);
    }
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    window.localStorage.setItem("gitlee:theme", next);
  };

  const toggleCollapse = () => {
    setCollapsed((prev) => {
      const next = !prev;
      window.localStorage.setItem("gitlee:sidebar_collapsed", String(next));
      return next;
    });
  };

  const visibleItems = implementedHrefs
    ? APP_NAV_ITEMS.filter((item) => implementedHrefs.includes(item.href))
    : APP_NAV_ITEMS;

  return (
    <div className="shell">
      <div
        className={`mobile-drawer-backdrop ${mobileOpen ? "visible" : ""}`}
        onClick={() => setMobileOpen(false)}
        aria-hidden="true"
      />

      <aside
        className={`app-sidebar ${collapsed ? "collapsed" : ""} ${mobileOpen ? "mobile-open" : ""}`.trim()}
        aria-label="Primary sidebar"
      >
        <div className="sidebar-brand">
          <Link href="/" className="brand-mark" onClick={() => setMobileOpen(false)}>
            <Image
              src="/brand/gitlee-mark.svg"
              alt="Gitlee"
              width={20}
              height={20}
              unoptimized
              style={{ borderRadius: 5, flexShrink: 0 }}
            />
            {!collapsed && <span>GITLEE</span>}
          </Link>

          <button
            type="button"
            className="btn-ghost btn-icon desktop-collapse-trigger"
            onClick={toggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>

          <button
            type="button"
            className="btn-ghost btn-icon mobile-menu-trigger"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
          >
            <X size={15} />
          </button>
        </div>

        <div className="nav-groups">
          {GROUPS_ORDER.map((group) => {
            const items = visibleItems.filter((item) => item.group === group);
            if (items.length === 0) return null;
            return (
              <div key={group}>
                {!collapsed && <div className="nav-group-label">{NAV_GROUP_LABELS[group]}</div>}
                <nav className="app-nav" aria-label={NAV_GROUP_LABELS[group]}>
                  {items.map((item) => {
                    const Icon = ICON_MAP[item.iconKey] ?? Activity;
                    const active = pathname === item.href;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        title={collapsed ? item.label : item.description}
                        className={active ? "nav-active" : undefined}
                        aria-current={active ? "page" : undefined}
                        onClick={() => setMobileOpen(false)}
                      >
                        <Icon size={15} style={{ flexShrink: 0 }} />
                        {!collapsed && <span>{item.label}</span>}
                      </Link>
                    );
                  })}
                </nav>
              </div>
            );
          })}
        </div>

        {!collapsed && (
          <div className="aside-note">
            <div className="mono" style={{ fontSize: 10, color: "var(--text-secondary)" }}>
              WORKSPACE BOUNDARY
            </div>
            <div style={{ marginTop: 4 }}>
              Session-scoped GitHub, LeetCode &amp; unified developer telemetry.
            </div>
          </div>
        )}
      </aside>

      <main className="app-main">
        <header className="app-topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn-ghost btn-icon mobile-menu-trigger"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
            >
              <Menu size={16} />
            </button>
            <span className="topbar-crumb">{getRouteBreadcrumb(pathname)}</span>
          </div>

          <div className="header-actions">
            <Link
              href={visibleItems.some((item) => item.href === "/settings") ? "/settings" : "/profile"}
              className="session-pill"
              title="Browser session status and settings"
            >
              <span className={`session-dot ${sessionActive ? "" : "inactive"}`.trim()} />
              <span>{sessionLabel}</span>
            </Link>

            <button
              type="button"
              className="btn-secondary btn-icon"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            >
              {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}
            </button>

            <Link
              href={visibleItems.some((item) => item.href === "/settings") ? "/settings" : "/profile"}
              aria-label="Session Settings"
              style={{ textDecoration: "none" }}
            >
              <button type="button" className="btn-secondary btn-icon" title="Settings">
                <Settings size={14} />
              </button>
            </Link>
          </div>
        </header>

        {children}
      </main>
    </div>
  );
}
