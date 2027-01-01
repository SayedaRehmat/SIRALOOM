import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Security and privacy | SIRALOOM",
  description: "Patient data on the laboratory's own servers, single sign-on, access by role and case, and a tamper-evident audit trail.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
