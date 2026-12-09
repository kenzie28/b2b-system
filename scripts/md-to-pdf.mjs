#!/usr/bin/env node
// Convert Markdown to PDFs in the repository root, set in Roboto.
//
//   ./md-to-pdf.sh
//   ./md-to-pdf.sh docs/domain-model.md
//
// With no files, every docs/*.md file is converted. Each PDF is named after
// the Markdown file and written to the repository root. Chrome or Chromium
// has to be installed; set CHROME_PATH if it is not found automatically.

import { execFileSync } from "child_process";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { Marked } from "marked";
import puppeteer from "puppeteer-core";

const scriptsDir = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(scriptsDir, "..");
const robotoDir = path.join(scriptsDir, "node_modules/@fontsource/roboto");
const monoDir = path.join(scriptsDir, "node_modules/@fontsource/roboto-mono");
const mermaidPath = path.join(scriptsDir, "node_modules/mermaid/dist/mermaid.min.js");

const ROBOTO_FACES = [
  "-latin-400-normal",
  "-latin-400-italic",
  "-latin-700-normal",
  "-latin-700-italic",
];
const ARROW_SVG = `<svg class="arrow" viewBox="0 0 14 8" aria-hidden="true"><path d="M0 4h12M8.5.8 12.8 4 8.5 7.2" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

function escapeHtml(value) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function slugify(text) {
  const slug = text
    .toLowerCase()
    .replace(/[`]/g, "")
    .replace(/[^\p{L}\p{N}\s-]/gu, "")
    .trim()
    .replace(/\s+/g, "-");
  return slug || "section";
}

function rewriteHref(href) {
  if (!href) return "";
  const match = href.match(/^([^?#]*\.md)(#.*)?$/);
  if (!match) return href;
  const file = path.posix.basename(match[1]).replace(/\.md$/, ".pdf");
  return file + (match[2] || "");
}

function fontFaces(cssFile, family, fragments) {
  const css = fs.readFileSync(cssFile, "utf8");
  const faces = [];
  for (const block of css.split("/*").slice(1)) {
    const name = block.slice(0, block.indexOf("*/"));
    if (!fragments.some((fragment) => name.includes(fragment))) continue;
    const weight = block.match(/font-weight:\s*(\d+)/)[1];
    const style = block.match(/font-style:\s*(\w+)/)[1];
    const range = block.match(/unicode-range:\s*([^;]+);/)[1].trim();
    const file = block.match(/url\(\.\/files\/([^)]+\.woff2)\)/)[1];
    const bytes = fs.readFileSync(path.join(path.dirname(cssFile), "files", file));
    faces.push(`@font-face {
  font-family: "${family}";
  font-style: ${style};
  font-weight: ${weight};
  font-display: block;
  src: url(data:font/woff2;base64,${bytes.toString("base64")}) format("woff2");
  unicode-range: ${range};
}`);
  }
  if (!faces.length) {
    throw new Error(`No ${family} faces matched in ${cssFile}`);
  }
  return faces.join("\n");
}

function replaceArrows(html) {
  const parts = html.split(/(<div class="mermaid">[\s\S]*?<\/div>)/g);
  return parts.map((part) => (part.startsWith("<div class=\"mermaid\">") ? part : part.replaceAll("→", ARROW_SVG))).join("");
}

function renderMarkdown(markdown) {
  const used = new Map();
  const marked = new Marked({ gfm: true });
  marked.use({
    renderer: {
      heading({ text, tokens, depth }) {
        const base = slugify(text);
        const seen = used.get(base) || 0;
        used.set(base, seen + 1);
        const id = seen === 0 ? base : `${base}-${seen}`;
        const html = this.parser.parseInline(tokens);
        return `<h${depth} id="${id}">${html}</h${depth}>\n`;
      },
      code({ text, lang }) {
        if (lang === "mermaid") {
          return `<div class="diagram"><div class="mermaid">${escapeHtml(text)}</div></div>\n`;
        }
        const cls = lang ? ` class="language-${escapeHtml(lang)}"` : "";
        return `<pre><code${cls}>${escapeHtml(text)}</code></pre>\n`;
      },
      link({ href, title, text, tokens }) {
        const html = this.parser.parseInline(tokens);
        const titleAttr = title ? ` title="${escapeHtml(title)}"` : "";
        const visible = (text || "").endsWith(".md") ? escapeHtml(text.replace(/\.md$/, ".pdf")) : html;
        return `<a href="${escapeHtml(rewriteHref(href))}"${titleAttr}>${visible}</a>`;
      },
    },
  });
  return replaceArrows(marked.parse(markdown));
}

function documentTitle(markdown, fallback) {
  const match = markdown.match(/^#\s+(.+)$/m);
  return match ? match[1].trim() : fallback;
}

function pageChrome(title, dateLabel, fontCss) {
  const header = `<style>${fontCss}</style>
    <div style="font-family: Roboto, sans-serif; font-weight: 400; font-size: 9px; color: #444; width: 100%; padding: 0 14mm; box-sizing: border-box;">${escapeHtml(title)}</div>`;
  const footer = `<style>${fontCss}</style>
    <div style="font-family: Roboto, sans-serif; font-weight: 400; font-size: 9px; color: #444; width: 100%; padding: 0 14mm; box-sizing: border-box; display: flex; justify-content: space-between;">
      <span>${escapeHtml(dateLabel)}</span>
      <span><span class="pageNumber"></span> / <span class="totalPages"></span></span>
    </div>`;
  return { header, footer };
}

const css = `
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    font-family: Roboto, sans-serif;
    font-size: 10.5pt;
    line-height: 1.4;
    color: #1c1c1c;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  h1 {
    font-size: 18pt;
    line-height: 1.2;
    font-weight: 700;
    margin: 0 0 0.45em;
  }
  h2 {
    font-size: 13pt;
    line-height: 1.25;
    font-weight: 700;
    margin: 1.15em 0 0.35em;
    padding-bottom: 0.12em;
    border-bottom: 0.6pt solid #222;
    break-after: avoid;
    page-break-after: avoid;
  }
  h3, h4 {
    font-size: 11.25pt;
    line-height: 1.3;
    font-weight: 700;
    margin: 0.9em 0 0.25em;
    break-after: avoid;
    page-break-after: avoid;
  }
  p { margin: 0.3em 0 0.45em; }
  a { color: inherit; text-decoration: underline; text-underline-offset: 1.5pt; }
  ul, ol { margin: 0.2em 0 0.55em; padding-left: 1.25em; }
  li { margin: 0.1em 0; }
  code {
    font-family: "Roboto Mono", Roboto, monospace;
    font-size: 0.88em;
  }
  svg.arrow {
    display: inline-block;
    width: 0.9em;
    height: 0.52em;
    margin: 0 0.08em;
    vertical-align: -0.02em;
  }
  pre {
    margin: 0.45em 0 0.75em;
    padding: 7pt 9pt;
    border: 0.5pt solid #c8c8c8;
    background: #f4f4f4;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    line-height: 1.35;
    break-inside: avoid;
    page-break-inside: avoid;
  }
  pre code { font-size: 8.5pt; }
  table {
    width: 100%;
    border-collapse: collapse;
    margin: 0.3em 0 0.7em;
    font-size: 9.2pt;
    line-height: 1.35;
  }
  thead { display: table-header-group; }
  tr { break-inside: avoid; page-break-inside: avoid; }
  th, td {
    border: 0.45pt solid #b0b0b0;
    padding: 3pt 5.5pt;
    vertical-align: top;
    text-align: left;
    overflow-wrap: break-word;
  }
  th { background: #ececec; font-weight: 700; }
  .diagram { margin: 8pt 0 12pt; }
  .mermaid { text-align: center; }
  .mermaid svg { max-width: 100%; height: auto; }
  section.keep {
    break-inside: avoid;
    page-break-inside: avoid;
  }
`;

function missingLibraries(chrome, libDir) {
  const env = { ...process.env };
  if (libDir) {
    env.LD_LIBRARY_PATH = env.LD_LIBRARY_PATH ? `${libDir}:${env.LD_LIBRARY_PATH}` : libDir;
  }
  let output = "";
  try {
    output = execFileSync("ldd", [chrome], { env, encoding: "utf8" });
  } catch (error) {
    output = `${error.stdout || ""}\n${error.stderr || ""}`;
  }
  return [...output.matchAll(/\t(\S+) => not found/g)].map((match) => match[1]);
}

function chromeLibraryPath(chrome) {
  if (!missingLibraries(chrome).length) return process.env.LD_LIBRARY_PATH || "";
  const cache = path.join(scriptsDir, ".cache/chrome-libs");
  const libDir = path.join(cache, "usr/lib/x86_64-linux-gnu");
  if (!fs.existsSync(path.join(libDir, "libnss3.so"))) {
    fs.mkdirSync(cache, { recursive: true });
    try {
      execFileSync("apt-get", ["download", "libnss3", "libnspr4", "libasound2"], {
        cwd: cache,
        stdio: "inherit",
      });
      for (const deb of fs.readdirSync(cache).filter((name) => name.endsWith(".deb"))) {
        execFileSync("dpkg-deb", ["-x", path.join(cache, deb), cache], { stdio: "inherit" });
      }
    } catch (error) {
      throw new Error(
        `Chrome is missing libraries (${missingLibraries(chrome).join(", ")}). Install libnss3, libnspr4, and libasound2, or allow apt-get download to fetch them.`,
        { cause: error }
      );
    }
  }
  const still = missingLibraries(chrome, libDir);
  if (still.length) {
    throw new Error(`Chrome is still missing libraries: ${still.join(", ")}`);
  }
  return process.env.LD_LIBRARY_PATH ? `${libDir}:${process.env.LD_LIBRARY_PATH}` : libDir;
}

function findChrome() {
  if (process.env.CHROME_PATH && fs.existsSync(process.env.CHROME_PATH)) {
    return process.env.CHROME_PATH;
  }
  const found = [];
  const home = process.env.HOME || "";
  const caches = [
    [path.join(home, ".cache/puppeteer/chrome"), "chrome-linux64", "chrome"],
    [path.join(home, ".cache/ms-playwright"), "chrome-linux", "chrome"],
  ];
  for (const [base, folder, bin] of caches) {
    if (!fs.existsSync(base)) continue;
    for (const version of fs.readdirSync(base)) {
      const candidate = path.join(base, version, folder, bin);
      if (fs.existsSync(candidate)) found.push(candidate);
    }
  }
  for (const candidate of [
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ]) {
    if (fs.existsSync(candidate)) found.push(candidate);
  }
  if (!found.length) {
    throw new Error("Chrome not found. Install Chrome or set CHROME_PATH.");
  }
  found.sort();
  return found[found.length - 1];
}

function sourceFiles(args) {
  if (!args.length) {
    const docsDir = path.join(root, "docs");
    return fs
      .readdirSync(docsDir)
      .filter((name) => name.endsWith(".md"))
      .sort()
      .map((name) => path.join(docsDir, name));
  }
  return args.map((arg) => {
    const fromCwd = path.resolve(arg);
    if (fs.existsSync(fromCwd)) return fromCwd;
    return path.resolve(root, arg);
  });
}

async function convert(browser, source, fontCss, headerFontCss, dateLabel) {
  const markdown = fs.readFileSync(source, "utf8");
  const title = documentTitle(markdown, path.basename(source, ".md"));
  const body = renderMarkdown(markdown);
  const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>${escapeHtml(title)}</title>
  <style>${fontCss}\n${css}</style>
</head>
<body>
${body}
</body>
</html>`;

  const page = await browser.newPage();
  try {
    await page.setViewport({ width: 688, height: 960, deviceScaleFactor: 1 });
    await page.setContent(html, { waitUntil: "load" });
    await page.emulateMediaType("print");
    await page.addScriptTag({ path: mermaidPath });
    const laidOut = await page.evaluate(async () => {
      await document.fonts.ready;
      const blocks = [...document.querySelectorAll(".mermaid")];
      if (blocks.length) {
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: "loose",
          fontFamily: "Roboto, sans-serif",
          theme: "neutral",
          themeVariables: { fontFamily: "Roboto, sans-serif" },
          flowchart: { htmlLabels: true, useMaxWidth: true, padding: 10, nodeSpacing: 28, rankSpacing: 36 },
        });
        await mermaid.run({ nodes: blocks, suppressErrors: true });
      }
      const errors = [];
      const maxDiagramHeight = 860;
      blocks.forEach((node, index) => {
        const message = node.textContent.includes("Syntax error") ? node.textContent.trim() : "";
        if (!node.querySelector("svg") || message) {
          errors.push(`diagram ${index + 1}: ${message || "no svg"}`);
        }
      });
      document.querySelectorAll(".diagram").forEach((host) => {
        const svg = host.querySelector("svg");
        const box = svg && svg.viewBox && svg.viewBox.baseVal;
        const maxWidth = host.clientWidth || document.body.clientWidth;
        if (box && box.width > 0 && box.height > 0) {
          const width = Math.min(maxWidth, box.width);
          const height = (box.height * width) / box.width;
          svg.setAttribute("width", String(width));
          svg.setAttribute("height", String(height));
          svg.style.width = `${width}px`;
          svg.style.height = `${height}px`;
          svg.style.maxWidth = "100%";
        }
        const measured = host.getBoundingClientRect().height;
        if (measured > maxDiagramHeight) {
          const scale = maxDiagramHeight / measured;
          const canvas = host.querySelector(".mermaid");
          canvas.style.transform = `scale(${scale})`;
          canvas.style.transformOrigin = "top center";
          host.style.height = `${measured * scale}px`;
          host.style.overflow = "hidden";
        }
        if (host.getBoundingClientRect().height <= maxDiagramHeight) {
          host.style.breakInside = "avoid";
          host.style.pageBreakInside = "avoid";
        }
      });
      const heads = [...document.querySelectorAll("h2, h3")];
      for (const head of heads) {
        const nodes = [head];
        let el = head.nextElementSibling;
        while (el && el.tagName !== "H2" && !(head.tagName === "H3" && el.tagName === "H3")) {
          nodes.push(el);
          el = el.nextElementSibling;
        }
        const height = nodes.reduce((sum, node) => sum + node.getBoundingClientRect().height, 0);
        if (height > 520 || nodes.length < 2) continue;
        const section = document.createElement("section");
        section.className = "keep";
        head.parentNode.insertBefore(section, head);
        for (const node of nodes) section.appendChild(node);
      }
      return { diagrams: blocks.length, errors };
    });
    if (laidOut.errors.length) {
      throw new Error(`${source}\n${laidOut.errors.join("\n")}`);
    }

    const dest = path.join(root, `${path.basename(source, ".md")}.pdf`);
    const { header, footer } = pageChrome(title, dateLabel, headerFontCss);
    await page.pdf({
      path: dest,
      format: "A4",
      printBackground: true,
      displayHeaderFooter: true,
      headerTemplate: header,
      footerTemplate: footer,
      margin: { top: "16mm", right: "14mm", bottom: "14mm", left: "14mm" },
    });
    const size = fs.statSync(dest).size;
    console.log(`${path.relative(root, source)} -> ${path.relative(root, dest)} (${laidOut.diagrams} diagrams, ${size} bytes)`);
  } finally {
    await page.close();
  }
}

async function main() {
  const args = process.argv.slice(2);
  if (args.includes("-h") || args.includes("--help")) {
    console.log(`Usage: node scripts/md-to-pdf.mjs [file.md ...]

Convert Markdown to Roboto PDFs in the repository root.
With no files, converts every docs/*.md file.`);
    return;
  }
  for (const file of [robotoDir, monoDir, mermaidPath]) {
    if (!fs.existsSync(file)) {
      throw new Error(`Missing ${path.relative(root, file)}. Run: npm install --prefix scripts`);
    }
  }

  const files = sourceFiles(args);
  if (!files.length) throw new Error("No markdown files to convert.");
  for (const file of files) {
    if (!fs.existsSync(file)) throw new Error(`File not found: ${file}`);
  }

  const fontCss = [
    fontFaces(path.join(robotoDir, "400.css"), "Roboto", ROBOTO_FACES.filter((name) => name.includes("-400-"))),
    fontFaces(path.join(robotoDir, "400-italic.css"), "Roboto", ["-latin-400-italic"]),
    fontFaces(path.join(robotoDir, "700.css"), "Roboto", ROBOTO_FACES.filter((name) => name.includes("-700-"))),
    fontFaces(path.join(robotoDir, "700-italic.css"), "Roboto", ["-latin-700-italic"]),
    fontFaces(path.join(monoDir, "400.css"), "Roboto Mono", ["-latin-400-normal"]),
    fontFaces(path.join(monoDir, "700.css"), "Roboto Mono", ["-latin-700-normal"]),
  ].join("\n");
  const headerFontCss = fontFaces(path.join(robotoDir, "400.css"), "Roboto", ["-latin-400-normal"]);
  const dateLabel = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());

  const chrome = findChrome();
  const browser = await puppeteer.launch({
    executablePath: chrome,
    headless: true,
    env: { ...process.env, LD_LIBRARY_PATH: chromeLibraryPath(chrome) },
    args: ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
  });
  try {
    for (const file of files) {
      await convert(browser, file, fontCss, headerFontCss, dateLabel);
    }
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error.message || error);
  process.exit(1);
});
