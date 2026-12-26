import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import "./globals.css";

export const metadata: Metadata = {
  title: "PolicyLens AI — Understand Your Insurance Policy",
  description:
    "Upload your insurance policy PDF and discover its benefits, limitations and important questions to ask — in simple language.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AppLayout>{children}</AppLayout>
      </body>
    </html>
  );
}
