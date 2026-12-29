/* STEP 42: small helpers of the request's gallery (Bashkangjitjet.jsx). */

/** 2 048 → "2 KB", 3 400 000 → "3,2 MB" (the size under a file). */
export function fileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return ''
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1).replace('.', ',')} MB`
}

/** The photo `by` places from `index` in a gallery of `total`, going round at both ends. */
export function galleryStep(index, by, total) {
  if (!total) return 0
  return (((index + by) % total) + total) % total
}
