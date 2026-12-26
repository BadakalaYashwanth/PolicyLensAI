/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Do not advertise the framework/version in headers.
  poweredByHeader: false,
  // Proxy API calls to the backend so the browser only ever talks to the
  // frontend origin (works behind preview proxies where localhost on the
  // dev machine is not the backend). Set BACKEND_INTERNAL_URL in
  // deployments where the API lives elsewhere; for local Step 3 dev the
  // backend runs on http://localhost:8000.
  //
  // Production note: BACKEND_INTERNAL_URL is read by the Next.js server at
  // runtime/build. In a Vercel deployment it must point at the deployed API
  // origin (https://...), and NEXT_PUBLIC_API_BASE_URL should stay "/api/v1"
  // so the browser uses same-origin rewrites. No backend secret is ever
  // exposed to the browser through this mechanism.
  async rewrites() {
    const backend = process.env.BACKEND_INTERNAL_URL || "http://localhost:8000";
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backend}/api/v1/:path*`,
      },
    ];
  },
  // Baseline security headers (Step 16 §6). Frame-ancestors/CSP are set at
  // the deployment edge (domain level) rather than here so embedded
  // previews of this build keep working; see
  // docs/production-environment-setup.md.
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
