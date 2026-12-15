import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* cacheComponents/partialPrefetching deliberately left off: every route
   * here is auth-gated and shows live Oracle data with no static/cacheable
   * content, so Cache Components' instant-navigation validation flagged
   * every single page as a "dropped segment" dev-mode error — a feature
   * mismatch, not a real bug, and it forced an awkward Date.now()-in-
   * useRef workaround in AuthGate.tsx for no actual benefit. */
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
