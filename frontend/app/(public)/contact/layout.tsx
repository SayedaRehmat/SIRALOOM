import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Contact and free pilot | SIRALOOM",
  description: "Ask for a free pilot with your own finished, de-identified cases.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
