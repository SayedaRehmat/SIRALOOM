import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Results on whole genomes and 100 published patients | SIRALOOM",
  description: "How SIRALOOM Germline was compared with Genome in a Bottle, Ensembl, gnomAD, ClinVar, ClinGen experts and 100 published patients.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
