import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Basic Instinct",
  description: "Your personal agent on Telegram.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
