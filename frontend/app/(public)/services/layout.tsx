import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Platform | SIRALOOM",
  description: "One case record, workflow engine, reference data and audit history for the genomic laboratory, on its own server.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
