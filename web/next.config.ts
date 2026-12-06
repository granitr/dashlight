import type { NextConfig } from "next";

// Static export: the Python server (obd-diag web) serves the built files and the API.
// Cache Components / Partial Prefetching aren't supported with output: "export".
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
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
