import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: { default: "SyncPlayer Preview", template: "%s · SyncPlayer" },
  description: "SyncPlayer for Windows, Android and the web.",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
