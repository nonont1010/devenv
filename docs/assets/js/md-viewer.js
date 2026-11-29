/**
 * Documentation hub Markdown viewer for GitHub Pages.
 * Fetches relative .md files, renders GFM via marked, sanitizes with DOMPurify,
 * and exposes Download raw / GitHub raw links.
 *
 * Deep links: ?doc=purpose.md  or  #doc=purpose.md
 */
import { marked } from "https://cdn.jsdelivr.net/npm/marked@15.0.12/+esm";
import DOMPurify from "https://cdn.jsdelivr.net/npm/dompurify@3.2.6/+esm";

const REPO_RAW =
  "https://raw.githubusercontent.com/nonont1010/devenv/main/docs/";
const REPO_BLOB =
  "https://github.com/nonont1010/devenv/blob/main/docs/";

marked.setOptions({
  gfm: true,
  breaks: false,
});

/** @type {HTMLElement | null} */
let root = null;
/** @type {HTMLElement | null} */
let bodyEl = null;
/** @type {HTMLElement | null} */
let titleEl = null;
/** @type {HTMLAnchorElement | null} */
let dlEl = null;
/** @type {HTMLAnchorElement | null} */
let rawEl = null;
/** @type {HTMLAnchorElement | null} */
let ghEl = null;
/** @type {string} */
let currentPath = "";

/**
 * Allow only same-origin relative markdown under docs/ (no .. escapes).
 * @param {string} path
 * @returns {string | null}
 */
export function normalizeDocPath(path) {
  if (!path || typeof path !== "string") return null;
  let p = path.trim().replace(/^\/+/, "");
  if (p.startsWith("docs/")) p = p.slice(5);
  if (!p.toLowerCase().endsWith(".md")) return null;
  if (p.includes("..") || p.includes("://") || p.startsWith("/")) return null;
  return p;
}

/**
 * @param {string} path
 */
function setToolbar(path) {
  currentPath = path;
  const name = path.split("/").pop() || path;
  if (titleEl) titleEl.textContent = name;
  if (dlEl) {
    dlEl.href = path;
    dlEl.setAttribute("download", name);
  }
  if (rawEl) rawEl.href = REPO_RAW + path;
  if (ghEl) ghEl.href = REPO_BLOB + path;
}

/**
 * Rewrite relative markdown links to open in the viewer when they point at .md.
 * External http(s) links get target=_blank.
 * @param {HTMLElement} container
 * @param {string} basePath  current doc path e.g. usermanual/README.md
 */
function wireInternalLinks(container, basePath) {
  const baseDir = basePath.includes("/")
    ? basePath.slice(0, basePath.lastIndexOf("/") + 1)
    : "";
  container.querySelectorAll("a[href]").forEach((a) => {
    const href = a.getAttribute("href") || "";
    if (href.startsWith("http://") || href.startsWith("https://") || href.startsWith("mailto:")) {
      a.setAttribute("target", "_blank");
      a.setAttribute("rel", "noopener noreferrer");
      return;
    }
    if (href.startsWith("#")) return;
    const [pathPart, hash] = href.split("#", 2);
    if (!pathPart) return;
    let resolved = pathPart;
    if (!resolved.startsWith("/")) {
      // resolve relative to current doc directory
      const stack = baseDir.split("/").filter(Boolean);
      for (const part of pathPart.split("/")) {
        if (part === "." || part === "") continue;
        if (part === "..") stack.pop();
        else stack.push(part);
      }
      resolved = stack.join("/");
    } else {
      resolved = resolved.replace(/^\/+/, "");
    }
    const norm = normalizeDocPath(resolved);
    if (norm) {
      a.setAttribute("href", `?doc=${encodeURIComponent(norm)}${hash ? "#" + hash : ""}`);
      a.addEventListener("click", (ev) => {
        ev.preventDefault();
        openDoc(norm);
      });
    }
  });
}

/**
 * @param {string} path
 */
export async function openDoc(path) {
  const norm = normalizeDocPath(path);
  if (!norm || !root || !bodyEl) return;
  setToolbar(norm);
  root.hidden = false;
  root.setAttribute("aria-busy", "true");
  bodyEl.innerHTML = `<p class="md-status">Loading <code>${escapeHtml(norm)}</code>…</p>`;
  root.scrollIntoView({ behavior: "smooth", block: "start" });

  try {
    const res = await fetch(norm, { credentials: "same-origin" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const text = await res.text();
    const dirty = marked.parse(text, { async: false });
    const clean = DOMPurify.sanitize(dirty, { USE_PROFILES: { html: true } });
    bodyEl.innerHTML = clean;
    wireInternalLinks(bodyEl, norm);
    const url = new URL(window.location.href);
    url.searchParams.set("doc", norm);
    history.replaceState({ doc: norm }, "", url);
  } catch (err) {
    const msg = err && err.message ? err.message : String(err);
    bodyEl.innerHTML = `<p class="md-error">Failed to load <code>${escapeHtml(norm)}</code>: ${escapeHtml(msg)}. Try <a href="${escapeHtml(norm)}" download>downloading the raw file</a> or open on <a href="${REPO_BLOB}${encodeURI(norm)}">GitHub</a>.</p>`;
  } finally {
    root.removeAttribute("aria-busy");
  }
}

export function closeDoc() {
  if (!root || !bodyEl) return;
  root.hidden = true;
  bodyEl.innerHTML = "";
  currentPath = "";
  const url = new URL(window.location.href);
  url.searchParams.delete("doc");
  history.replaceState({}, "", url);
}

/** @param {string} s */
function escapeHtml(s) {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function readInitialDoc() {
  const params = new URLSearchParams(window.location.search);
  const fromQuery = params.get("doc");
  if (fromQuery) return fromQuery;
  const hash = window.location.hash || "";
  if (hash.startsWith("#doc=")) return decodeURIComponent(hash.slice(5));
  return null;
}

function mount() {
  root = document.getElementById("md-viewer");
  bodyEl = document.getElementById("md-body");
  titleEl = document.getElementById("md-title");
  dlEl = document.getElementById("md-download");
  rawEl = document.getElementById("md-raw");
  ghEl = document.getElementById("md-github");
  const closeBtn = document.getElementById("md-close");
  if (!root || !bodyEl) return;

  document.querySelectorAll("[data-md]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      // Download / external links inside the card must not open the viewer.
      const t = /** @type {HTMLElement} */ (ev.target);
      if (t.closest("a[download], a[href^='http']")) return;
      const path = el.getAttribute("data-md");
      if (!path) return;
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button === 1) return;
      if (t.closest("a[href^='?doc=']") || el.matches("a, article, button")) {
        ev.preventDefault();
        openDoc(path);
      }
    });
  });

  if (closeBtn) closeBtn.addEventListener("click", () => closeDoc());

  const initial = readInitialDoc();
  if (initial) openDoc(initial);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mount);
} else {
  mount();
}
