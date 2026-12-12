const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const tick = () => new Promise(resolve => setImmediate(resolve));
const response = data => ({ ok: true, text: async () => JSON.stringify(data) });

test("Canva ignores late login responses after switching API and clears private tasks", async () => {
  const elements = {};
  function element(id) {
    return elements[id] ||= {
      value: "", style: {}, classList: { toggle() {} }, setAttribute() {},
      addEventListener(name, callback) { this[name] = callback; },
      removeChild() { this.firstChild = null; }, appendChild() {}
    };
  }
  const storage = new Map();
  let finishLogin;
  const document = {
    getElementById: element, querySelector: element, querySelectorAll: () => [],
    createElement: element
  };
  const window = {
    location: new URL("https://example.my.canva.site/"),
    sessionStorage: { getItem: k => storage.get(k), setItem: (k,v) => storage.set(k,v),
                      removeItem: k => storage.delete(k) }
  };
  const requests = [];
  async function fetch(url, options) {
    requests.push(options.headers);
    if (url.endsWith("/login")) return new Promise(resolve => { finishLogin = resolve; });
    return response({ user: null, posts: [] });
  }
  vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, "../../services/forum/web/canva.js"), "utf8"),
    { window, document, fetch, URL, URLSearchParams, clearTimeout, setTimeout() {} });
  await tick();
  element("u-login").click();
  element("task-detail").firstChild = {};
  element("cfg-base").value = "http://localhost:8000";
  element("cfg-save").click();
  finishLogin(response({ id: 1, name: "Old", token: "old-session" }));
  await tick();
  assert.equal(element("task-detail").firstChild, null);
  assert.equal(storage.has("cfp.token"), false);
  assert.ok(requests.every(h => !h.Authorization));
  assert.doesNotMatch(element("who").textContent, /Old/);
});
