import type { Metadata } from "next";
import { DashboardShellClient } from "@/components/layout/dashboard-shell-client";

export const metadata: Metadata = {
  robots: {
    index: false,
    follow: false,
  },
};

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return <DashboardShellClient>{children}</DashboardShellClient>;
}
