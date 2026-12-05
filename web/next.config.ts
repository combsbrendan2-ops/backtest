import type { NextConfig } from "next";

// The browser calls /api/...; Next forwards those requests to the Python API.
// (Same origin for the browser, so no CORS setup is needed.)
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  devIndicators: false,
  // Don't auto-generate AGENTS.md files for AI coding tools.
  agentRules: false,
  experimental: { agentUpgrade: false },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default config;
