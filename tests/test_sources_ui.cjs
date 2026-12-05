const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

class Element {
  constructor(tagName) { this.tagName = tagName; this.children = []; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  addEventListener() {}
  setAttribute(name, value) { this[name] = value; }
  scrollIntoView() {}
  set innerHTML(_) { throw new Error("Untrusted source must be rendered as text"); }
}

function render(sources) {
  const roots = new Map();
  const document = {
    querySelector(selector) {
      if (!roots.has(selector)) roots.set(selector, new Element("root"));
      return roots.get(selector);
    },
    createElement: (tag) => new Element(tag),
  };
  const context = vm.createContext({ document, URL, fetch: async () => ({ ok: true, json: async () => [] }) });
  const code = fs.readFileSync(path.join(__dirname, "../ingest/static/app.js"), "utf8");
  vm.runInContext(code, context);
  context.appendMessage("assistant", "Resposta [Source 1].", sources);
  return roots.get("#messages").children[0];
}

function find(node, tag) {
  return [ ...(node.tagName === tag ? [node] : []), ...node.children.flatMap((child) => find(child, tag)) ];
}

test("expandable passages preserve exact commands and source numbering", () => {
  const content = "## Exemplo\n```bash\nnmap -sS -p 443 localhost\n```";
  const message = render([
    { label: "Source 1", title: "SYN", source: "https://nmap.org/book/synscan.html", content },
    { label: "Source 2", title: "Notas", source: "upload:notes.md", content: "Texto local" },
  ]);
  assert.equal(find(message, "details").length, 2);
  assert.equal(find(message, "summary")[0].textContent, "[Source 1] SYN");
  assert.equal(find(message, "pre")[0].textContent, content);
  assert.equal(find(message, "a")[0].href, "https://nmap.org/book/synscan.html");
  assert.equal(find(message, "a")[0].rel, "noopener noreferrer");
  assert.equal(find(message, "a").length, 1);
});

test("source HTML is text and executable URL schemes are not links", () => {
  const content = '<img src=x onerror="alert(1)">';
  const message = render([{ title: "<script>alert(1)</script>", source: "javascript:alert(1)", content }]);
  assert.equal(find(message, "a").length, 0);
  assert.equal(find(message, "pre")[0].textContent, content);
  assert.equal(find(message, "summary")[0].textContent, "[Source 1] <script>alert(1)</script>");
});
