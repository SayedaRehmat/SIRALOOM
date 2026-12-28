"use client";

import Link from "next/link";
import { LegalPage } from "../../../components/legal-page";
import agreement from "../../../lib/license-agreement.json";

export default function LicenseAgreement() {
  return <LegalPage
    title={agreement.title}
    effective={{ en: <>Version {agreement.version}, <bdi>{agreement.date}</bdi></>, ar: <>النسخة {agreement.version}، <bdi>{agreement.date}</bdi></> }}
    sections={agreement.sections}
    footer={{ en: <>See also our <Link href="/privacy">Privacy Policy</Link> and our <Link href="/refund-policy">Refund Policy</Link>.</>,
      ar: <>راجع أيضًا <Link href="/privacy">سياسة الخصوصية</Link> و<Link href="/refund-policy">سياسة الاسترداد</Link>.</> }}
  />;
}
