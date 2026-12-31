import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "SIRALOOM Germline: SNV and indel interpretation, VCF to report",
  description: "Interpretation of inherited SNVs and small indels for panels, exomes, genomes and families with ACMG/AMP criteria, on the laboratory's own server.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
