import DOMPurify from "dompurify";

// Only inline images and in-page anchors survive; any remote or javascript: URL is dropped with its attribute.
const SAFE_URI = /^(?:#|data:image\/(?:png|jpe?g|gif|webp);)/i;

export const sanitizeHtml = (html: string, forbidAttr: string[] = []): string =>
  DOMPurify.sanitize(html, { ALLOWED_URI_REGEXP: SAFE_URI, FORBID_TAGS: ["link", "style"], FORBID_ATTR: forbidAttr });

/** The CSP meta is the second line of defence: nothing remote loads even if the sanitizer misses a URL. */
export const previewSrcDoc = (clean: string): string =>
  `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">${clean}`;
