import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Watermark Robustness Tester — Steg.AI",
  description: "Upload an image, embed an invisible forensic watermark, run 8 real-world attacks, see which ones it survives.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
