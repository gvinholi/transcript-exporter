import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Site estático (pasta out/) servido pelo próprio backend.
  output: "export",
  // cacheComponents/partialPrefetching não são compatíveis com
  // export estático e não fazem diferença numa página só cliente.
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
