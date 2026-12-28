import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { TEXT_BLOCKS, paginate } from './tekst'
import './vendim.css'

/* The fine decision on US Letter paper (STEP 35): the blocks of tekst.buildDocument laid out exactly as
   the official decisions — Times New Roman 12 justified, Calibri header lines, 1.27 cm margins. The
   blocks are measured once and split into pages (a block never breaks); the editor's preview and the
   printed copy use the same pages, so what is printed is what the preview shows. The document is always
   Albanian (lang="sq"), whatever the interface language. */

const PAGE_HEIGHT_PX = 1056 // 11 in at 96 px / in
const MARGIN_PX = 48 // 1.27 cm
const PRINT_SHORTER_PX = 2 // the printed page is 2 px shorter (vendim.css), so no rounding adds a blank page
// a page is filled up to what the PRINTED page holds: a block at the very bottom is never cut off on paper
const CONTENT_HEIGHT = PAGE_HEIGHT_PX - 2 * MARGIN_PX - PRINT_SHORTER_PX
const PAGE_WIDTH_PX = 816 // 8.5 in

function Runs({ runs }) {
  return runs.map((r, index) => {
    const classes = [r.b && 'font-bold', r.i && 'italic', r.u && 'underline', r.missing && 'vendim-mungon']
      .filter(Boolean)
      .join(' ')
    return (
      <span key={index} className={classes || undefined} data-field={r.field} data-missing={r.missing || undefined}>
        {r.t}
      </span>
    )
  })
}

function Block({ block }) {
  // a fixed paragraph (STEP 39): a click anywhere on it opens its text in the drawer
  const part = { 'data-part': block.id, 'data-text': TEXT_BLOCKS.includes(block.id) ? `tekste.${block.id}` : undefined }
  switch (block.kind) {
    case 'emblems':
      return (
        <div className="vendim-emblemat" {...part}>
          <img src="/emblema/kosova.svg" alt="Stema e Republikës së Kosovës" data-emblem="kosova" />
          <img src="/emblema/vushtrri.svg" alt="Stema e Komunës së Vushtrrisë" data-emblem="vushtrri" />
        </div>
      )
    case 'header':
      return (
        <div className="vendim-koka calibri" {...part}>
          <span>{block.left}</span>
          <span>{block.right}</span>
        </div>
      )
    case 'center':
      return (
        <p className={`vendim-qender calibri vendim-${block.size}`} {...part}>
          {block.text}
        </p>
      )
    case 'number':
      return (
        <div className="vendim-numri" {...part}>
          <span data-field="numri">{block.number}</span>
          <span data-field="data_vendimit">{block.date || '________'}</span>
        </div>
      )
    case 'title':
      return (
        <p className="vendim-titull" {...part}>
          {block.text}
        </p>
      )
    case 'subtitle':
      return (
        <p className="vendim-nentitull" {...part}>
          {block.text}
        </p>
      )
    case 'point':
      return (
        <div className="vendim-pika" {...part}>
          <p>
            <span className="font-bold">{block.number}.</span> <Runs runs={block.runs} />
          </p>
          {block.after && (
            <p className="vendim-pas">
              <Runs runs={block.after} />
            </p>
          )}
        </div>
      )
    case 'signature':
      return (
        <table className="vendim-nenshkrimi" {...part}>
          <tbody>
            {Array.from({ length: Math.max(block.left.length, block.right.length) }, (_, row) => (
              <tr key={row}>
                <td data-side="left">{block.left[row] ?? ''}</td>
                <td data-side="right" className={row === 0 ? 'font-bold' : undefined}>
                  {block.right[row] ?? ''}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )
    default:
      return (
        <p {...part}>
          <Runs runs={block.runs} />
        </p>
      )
  }
}

function Pages({ blocks, pages, testid }) {
  const byId = new Map(blocks.map((b) => [b.id, b]))
  return pages.map((ids, index) => (
    <div key={index} className="vendim-faqe vendim-doc" lang="sq" data-testid={testid ? `${testid}-faqe` : undefined} data-page={index + 1}>
      {ids.map((id) => byId.get(id)).filter(Boolean).map((block) => (
        <Block key={block.id} block={block} />
      ))}
    </div>
  ))
}

/** Measures the blocks and splits them into pages: [[ids of page 1], …]. */
function usePages(blocks) {
  const measure = useRef(null)
  const [pages, setPages] = useState([blocks.map((b) => b.id)])
  const ids = blocks.map((b) => b.id).join('|')
  useEffect(() => {
    const root = measure.current
    if (!root) return undefined
    const observer = new ResizeObserver(() => {
      // printing hides the app (and this off-screen measurer with it): every block then measures 0 and would
      // all land on page 1, clipped. Keep the pages measured on screen until the measurer is shown again.
      if (!root.getClientRects().length) return
      const heights = [...root.children].map((child) => {
        const style = getComputedStyle(child)
        return [child.dataset.part, child.getBoundingClientRect().height + parseFloat(style.marginTop) + parseFloat(style.marginBottom)]
      })
      const next = paginate(heights, CONTENT_HEIGHT)
      setPages((current) => (JSON.stringify(current) === JSON.stringify(next) ? current : next))
    })
    for (const child of root.children) observer.observe(child)
    return () => observer.disconnect()
  }, [ids])
  return [measure, pages]
}

/** The scale that fits a Letter page into the preview column. */
function useFit() {
  const frame = useRef(null)
  const [zoom, setZoom] = useState(1)
  useEffect(() => {
    const element = frame.current
    if (!element) return undefined
    const observer = new ResizeObserver(([entry]) => setZoom(Math.min(1, entry.contentRect.width / PAGE_WIDTH_PX)))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [frame, zoom]
}

/** The preview (scaled to the column) and, for "Printo", the printed copy outside the app's layout.
    `editable`: a click on a value of the document calls onField with its field ("pala.emri", "shuma", …). */
export default function VendimDokument({ blocks, printable = true, editable = false, onField }) {
  const [measure, pages] = usePages(blocks)
  const [frame, zoom] = useFit()
  const pick = (event) => {
    const field = event.target.closest?.('[data-field]')?.dataset.field ?? event.target.closest?.('[data-text]')?.dataset.text
    if (field) onField?.(field)
  }
  return (
    <div ref={frame} className="w-full" data-testid="vendim-preview" data-pages={pages.length}>
      <div className="vendim-matja vendim-doc" aria-hidden="true" ref={measure}>
        {blocks.map((block) => (
          <Block key={block.id} block={block} />
        ))}
      </div>
      <div className={`flex flex-col items-center gap-4${editable ? ' vendim-editable' : ''}`} style={{ zoom }} onClick={editable ? pick : undefined}>
        <Pages blocks={blocks} pages={pages} testid="vendim" />
      </div>
      {printable &&
        createPortal(
          <div className="vendim-print" data-testid="vendim-print">
            <Pages blocks={blocks} pages={pages} />
          </div>,
          document.body,
        )}
    </div>
  )
}
