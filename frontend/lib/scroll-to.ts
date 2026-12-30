"use client";
/** Moves the page to a part of it. The bar of the case stands over the top and hid the title of that part. */
export function scrollToPart(part: Element | null | undefined) {
  if (!part) return;
  const bar = document.querySelector<HTMLElement>(".case-bar")?.offsetHeight ?? 0;
  window.scrollTo({ top: part.getBoundingClientRect().top + window.scrollY - bar - 12, behavior: "smooth" });
}
