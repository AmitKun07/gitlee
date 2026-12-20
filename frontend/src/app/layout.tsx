import type { Metadata, Viewport } from "next";
import { AppProviders } from "@/providers/app-providers";
import "./globals.css";

function resolveMetadataBase(): URL {
  const raw =
    process.env.NEXT_PUBLIC_SITE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
    "http://localhost:3000";
  try {
    return new URL(raw);
  } catch {
    return new URL("http://localhost:3000");
  }
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0B0F14" },
    { media: "(prefers-color-scheme: light)", color: "#F4F4F6" },
  ],
  width: "device-width",
  initialScale: 1,
};

export const metadata: Metadata = {
  metadataBase: resolveMetadataBase(),
  applicationName: "Gitlee",
  title: {
    default: "Gitlee — Developer Intelligence Platform",
    template: "%s | Gitlee",
  },
  description:
    "Track, analyze, and compare your GitHub and LeetCode development journey with Gitlee.",
  alternates: {
    canonical: "/",
  },
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/favicon.svg", type: "image/svg+xml" },
      { url: "/icon-16x16.png", sizes: "16x16", type: "image/png" },
      { url: "/icon-32x32.png", sizes: "32x32", type: "image/png" },
    ],
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
    shortcut: ["/favicon.ico"],
  },
  openGraph: {
    type: "website",
    siteName: "Gitlee",
    title: "Gitlee — Developer Intelligence Platform",
    description:
      "Unify your GitHub and LeetCode journey with analytics, insights, and an AI developer coach.",
    url: "/",
    images: [
      {
        url: "/og/gitlee-default.png",
        width: 1200,
        height: 630,
        alt: "Gitlee — Developer Intelligence Platform",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "Gitlee — Developer Intelligence Platform",
    description:
      "Track, analyze, and compare your GitHub and LeetCode development journey with Gitlee.",
    images: ["/og/gitlee-default.png"],
  },
  manifest: "/manifest.webmanifest",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" data-theme="dark">
      <body>
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
