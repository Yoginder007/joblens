import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";
const api = new URL(process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000");

// What a page may load, and where it may send data. If somebody gets a script
// into the page, it can't pass a login on to an address that isn't listed here.
// Next.js and next-themes need the inline scripts.
const contentPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https://www.google.com https://*.gstatic.com", // company icons
  "font-src 'self'",
  `connect-src 'self' ${api.origin}${isDev ? " ws:" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  ...(api.protocol === "https:" ? ["upgrade-insecure-requests"] : []),
].join("; ");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "Content-Security-Policy", value: contentPolicy },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      ],
    }];
  },
  experimental: {
    // Import only the parts of these that are used; Next.js doesn't do it by itself for them.
    optimizePackageImports: ["framer-motion", "@base-ui/react"],
  },
};

export default nextConfig;
