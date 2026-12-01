import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pico Bot",
  description: "Pico Bot — AI-powered voice assistant",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gray-950 text-white antialiased">
        {children}
      </body>
    </html>
  );
}
