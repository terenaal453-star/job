import path from "path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: path.resolve(__dirname),
  skipTrailingSlashRedirect: true,
  async rewrites() {
    const internalApi =
      process.env.INTERNAL_API_URL || "http://127.0.0.1:8000/api/v1";
    return [
      {
        source: "/api/v1/:path*/",
        destination: `${internalApi}/:path*/`,
      },
      {
        source: "/api/v1/:path*",
        destination: `${internalApi}/:path*`,
      },
    ];
  },
};

export default nextConfig;
