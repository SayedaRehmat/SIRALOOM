/** On a narrow screen the row of tabs is wider than the screen: move it so that the open one is seen. The page itself does not move. */
export function showActiveTab(selector: string) {
  const row = document.querySelector<HTMLElement>(selector);
  const open = row?.querySelector<HTMLElement>("[aria-current=page]");
  if (!row || !open || row.scrollWidth <= row.clientWidth) return;
  const a = row.getBoundingClientRect(), b = open.getBoundingClientRect();
  if (b.left < a.left || b.right > a.right) row.scrollLeft += (b.left + b.right) / 2 - (a.left + a.right) / 2;
}
