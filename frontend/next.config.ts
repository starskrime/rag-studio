import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // Compression buffers chunks; off so SSE (T07) reaches the browser incrementally.
  compress: false,
  // Next buffers proxied request bodies and truncates them at 10MB, which hangs an upload; keep it above MAX_UPLOAD_MB plus multipart overhead (the API refuses larger bodies with a 413).
  experimental: { proxyClientMaxBodySize: "64mb" },
  // Evaluated at build time (docs/decisions.md, Containers): API_URL is a build arg.
  async rewrites() {
    const api = process.env.API_URL ?? "http://localhost:8000";
    return [{ source: "/api/v1/:path*", destination: `${api}/api/v1/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
        ],
      },
    ];
  },
};

export default nextConfig;
