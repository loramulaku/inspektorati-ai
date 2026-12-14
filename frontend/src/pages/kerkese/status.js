import { STATUS_TONES } from '../../labels'

// Colour of each request status on the public pages (design spec 6.3);
// the wording is translated: publicStatus.<status>. Request types: types.<lloji>.
// STEP 27: the same colours as the staff pages (labels.js); the public wording differs
export const PUBLIC_STATUS_TONE = STATUS_TONES.kerkesa

export const TRACKING_PATTERN = /^VU-\d{4}-\d{4,}$/
