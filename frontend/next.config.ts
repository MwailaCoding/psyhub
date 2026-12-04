import type { NextConfig } from "next";

const apiProxyTarget =
  process.env.API_PROXY_TARGET?.replace(/\/+$/, "") || "http://localhost:8000";
const isPublicPreview =
  process.env.NEXT_PUBLIC_PUBLIC_PREVIEW_MODE?.trim().toLowerCase() === "true";
const useStandaloneOutput =
  process.env.NEXT_OUTPUT_STANDALONE?.trim().toLowerCase() === "true";

const nextConfig: NextConfig = {
  ...(useStandaloneOutput ? { output: "standalone" as const } : {}),
  images: {
    // Allow deterministic rendering of staged brand PNGs and local photos without runtime image proxy distortion
    unoptimized: true,
  },
  async rewrites() {
    if (isPublicPreview) {
      return [];
    }
    return [
      {
        source: "/api/backend/:path*",
        destination: `${apiProxyTarget}/:path*`,
      },
    ];
  },
};

export default nextConfig;
