import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "For laboratories | SIRALOOM",
  description: "Installation, data, roles, validation and the questions laboratories ask about variant interpretation software.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
