import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Pricing | SIRALOOM",
  description: "Plans for laboratories from $499 a month, with all functions in every plan.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
