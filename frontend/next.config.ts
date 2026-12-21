import type { NextConfig } from "next";

// STATIC_EXPORT=1: plain HTML/JS in out/, served by the FastAPI backend itself
// (scripts/console.sh), so the laptop needs no Node.js at all.
const staticExport = process.env.STATIC_EXPORT === "1";

const nextConfig: NextConfig = {
  /* cacheComponents/partialPrefetching deliberately left off: every route
   * here is auth-gated and shows live Oracle data with no static/cacheable
   * content, so Cache Components' instant-navigation validation flagged
   * every single page as a "dropped segment" dev-mode error — a feature
   * mismatch, not a real bug, and it forced an awkward Date.now()-in-
   * useRef workaround in AuthGate.tsx for no actual benefit. */
  ...(staticExport ? { output: "export" as const, trailingSlash: true } : {}),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
