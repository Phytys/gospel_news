import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import "@fontsource-variable/newsreader/standard.css";
import "@fontsource-variable/newsreader/standard-italic.css";
import "@fontsource-variable/dm-sans";
import "./globals.css";
import { Providers } from "./providers";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export const metadata: Metadata = {
  title: "Gospel Lens",
  description: "Explore a thought or question through the Gospels. Reflections in English and Swedish.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // The content security policy uses a fresh script nonce for every document.
  await connection();
  return (
    <html lang="en">
      <body><Providers>{children}</Providers></body>
    </html>
  );
}
