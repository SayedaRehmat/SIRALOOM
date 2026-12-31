import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Video: a family genome from VCF to report | SIRALOOM",
  description: "A family genome with 6.8 million variants in under two minutes.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
