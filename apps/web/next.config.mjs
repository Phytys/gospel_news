const api = (process.env.NEXT_PUBLIC_API_URL ?? "").trim();
if (api && (process.env.NODE_ENV !== "development" || !/^http:\/\/(localhost|127\.0\.0\.1):\d{1,5}\/?$/.test(api))) {
  throw new Error("Leave NEXT_PUBLIC_API_URL empty. Only local development can use a loopback API.");
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  images: { unoptimized: true },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
      ],
    }];
  },
};

export default nextConfig;
