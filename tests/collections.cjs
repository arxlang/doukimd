const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");

test("filter before pagination and reset the current page on edits", () => {
  const posts = ["Moon Mira", "Stars Sam", "Data Mira"].map(textContent => ({ textContent }));
  const controls = { hidden: true };
  const filter = new EventTarget();
  const previous = new EventTarget();
  const next = new EventTarget();
  const status = {};
  const document = {
    querySelectorAll: selector => selector === "[data-post]" ? posts : [],
    getElementById: id => ({ controls, filter, previous, next, status })[id],
  };
  filter.value = "";
  vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), { document });

  const visible = () => posts.filter(p => !p.hidden).map(p => p.textContent);
  assert.equal(controls.hidden, false);
  assert.deepEqual(visible(), ["Moon Mira", "Stars Sam"]);
  assert.equal(previous.disabled, true);
  next.dispatchEvent(new Event("click"));
  assert.deepEqual(visible(), ["Data Mira"]);
  assert.equal(status.textContent, "Page 2 of 2");
  assert.equal(next.disabled, true);
  previous.dispatchEvent(new Event("click"));
  assert.equal(status.textContent, "Page 1 of 2");
  next.dispatchEvent(new Event("click"));
  filter.value = " MIRA ";
  filter.dispatchEvent(new Event("input"));
  assert.deepEqual(visible(), ["Moon Mira", "Data Mira"]);
  assert.equal(status.textContent, "Page 1 of 1");
  assert.ok(previous.disabled && next.disabled);
  filter.value = "missing";
  filter.dispatchEvent(new Event("input"));
  assert.deepEqual(visible(), []);
  assert.equal(status.textContent, "No matches");
  filter.value = "";
  filter.dispatchEvent(new Event("input"));
  assert.equal(status.textContent, "Page 1 of 2");
  assert.equal(next.disabled, false);
});
