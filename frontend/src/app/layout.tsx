import type { Metadata } from "next";
import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";
import { KbNotFoundNotice, KbSelector } from "@/components/kb-selector";
import { Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "OpenRAG",
  description: "Local-first RAG studio",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" style={{ colorScheme: "dark" }}>
      <body>
        <Providers>
          <AppShell
            selector={
              <Suspense>
                <KbSelector />
              </Suspense>
            }
            notice={
              <Suspense>
                <KbNotFoundNotice />
              </Suspense>
            }
          >
            {children}
          </AppShell>
        </Providers>
      </body>
    </html>
  );
}
