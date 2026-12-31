import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "For laboratories | SIRALOOM",
  description: "Installation, data, roles, validation and the questions to ask every supplier of variant interpretation software.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
