import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "SQL Analyst"
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
