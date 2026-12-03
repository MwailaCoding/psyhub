import type { NextConfig } from "next";

const apiProxyTarget =
  process.env.API_PROXY_TARGET?.replace(/\/+$/, "") || "http://localhost:8000";

const nextConfig: NextConfig = {
  images: {
    // Allow deterministic rendering of staged brand PNGs without runtime image proxy distortion
    unoptimized: true,
  },
  async rewrites() {
    return [
      {
        source: "/api/backend/:path*",
        destination: `${apiProxyTarget}/:path*`,
      },
    ];
  },
};

export default nextConfig;
