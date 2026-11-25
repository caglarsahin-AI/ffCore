// An address a source system gave us (Confluence `_links.webui`, SharePoint `webUrl`, a cited
// source's `source_url`) becomes a link only when it is an absolute http(s) URL; anything else
// (javascript:, data:, vbscript:, a scheme-relative //host) is not a link (16-3-2 r2, R-16-0029
// MINOR-1). The one rule for every external source link in the console.
export function externalHref(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}
