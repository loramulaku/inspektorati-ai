/* STEP 34: one style for every data table. The table scrolls inside its card under a sticky
   header (the page's title and actions stay in view), with the same row height everywhere.
   STEP 36: `table` (index.css .data-table) gives the lines, the header, zebra + hover rows and the
   numbers' figures; in a cell, `num` = right-aligned number, `date` = one line, `wrap` = long text.
   `scroll` is the frame of a small table that is not in a card: it scrolls sideways on a phone. */
export const TABLE = {
  table: 'data-table',
  scroll: 'max-w-full overflow-x-auto',
  card: '!gap-0 !p-0 overflow-hidden',
  frame: 'max-h-[calc(var(--app-h,100dvh)-112px)] overflow-auto',
  head: 'sticky top-0 z-10 bg-sunken shadow-[inset_0_-1px_0_var(--color-line)]',
  headRow: 'text-left text-eyebrow font-bold tracking-wide text-ink-2 uppercase',
  th: 'px-3 py-2.5 first:pl-5 last:pr-5',
  td: 'px-3 py-2.5 first:pl-5 last:pr-5',
}
