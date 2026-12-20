import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/p/"],
        disallow: [
          "/api/",
          "/profile",
          "/github",
          "/leetcode",
          "/activity",
          "/analytics",
          "/insights",
          "/compare",
          "/ai-coach",
          "/goals",
          "/settings",
          "/offline",
        ],
      },
    ],
    sitemap: "/sitemap.xml",
  };
}
