/* STEP 34: one style for every data table. The table scrolls inside its card under a sticky
   header (the page's title and actions stay in view), with the same row height everywhere.
   STEP 36: `table` (index.css .data-table) gives the lines, the header, zebra + hover rows and the
   numbers' figures (STEP 37: blue lines, a light blue header, rounded corners); in a cell, `num` = right-aligned number, `date` = one line, `wrap` = long text.
   `scroll` is the frame of a small table that is not in a card: it scrolls sideways on a phone. */
export const TABLE = {
  table: 'data-table',
  scroll: 'max-w-full overflow-x-auto',
  card: 'table-card !gap-0 !p-0 overflow-hidden !border-table-edge',
  frame: 'max-h-[calc(var(--app-h,100dvh)-112px)] overflow-auto',
  head: 'sticky top-0 z-10 bg-table-head shadow-[inset_0_-1px_0_var(--color-table-edge)]',
  headRow: 'text-left text-eyebrow font-bold tracking-wide text-ink-2 uppercase',
  th: 'px-3 py-2.5 first:pl-5 last:pr-5',
  td: 'px-3 py-2.5 first:pl-5 last:pr-5',
  // STEP 44: a table page that fits the window (AppShell fill="table"): the card takes the height left under the
  // filters and its frame scrolls, so the page itself never grows past the window
  fitCard: 'min-h-[320px] flex-1',
  fitFrame: 'min-h-0 flex-1 !max-h-none print:!max-h-none',
}
