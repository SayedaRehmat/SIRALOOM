import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Evidence: tests against published answers | SIRALOOM",
  description: "How SIRALOOM Germline was compared with Genome in a Bottle, Ensembl, gnomAD, ClinVar, ClinGen experts and 100 published patients, and what was not tested.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
