import type { Metadata } from "next";
import Link from "next/link";
import { TopNav } from "../components/TopNav";
import "./style.css";

export const metadata: Metadata = {
  title: "CloudPulse AI · Crash Prevention & Recovery",
  description:
    "Monitor live application health, catch overloads early, review AI-prepared fixes, and verify recovery.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <header>
          <div className="bar">
            <Link href="/" className="brand">
              <span className="brandmark" aria-hidden="true">
                <i />
                <i />
                <i />
                <i />
              </span>
              CloudPulse <b>AI</b>
            </Link>
            <TopNav />
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
