import type { MetadataRoute } from "next";

const PAGES = ["", "/services", "/services/variant", "/evidence", "/about", "/pricing", "/demo", "/contact", "/get-siraloom", "/license-agreement", "/terms", "/privacy", "/refund-policy"];

export default function sitemap(): MetadataRoute.Sitemap {
  return PAGES.map((page) => ({ url: `https://siraloom.vercel.app${page}` }));
}
