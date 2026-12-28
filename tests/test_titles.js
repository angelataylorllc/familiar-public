// Same titles as tests/test_digest.py. stripItemBatches must match plain_title.
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const cases = JSON.parse(fs.readFileSync(path.join(__dirname, "title_cases.json"), "utf8"));
const src = fs.readFileSync(path.join(__dirname, "../web/tasktext.js"), "utf8");
const sandbox = {};
vm.runInNewContext(src, sandbox);

let failed = 0;
for (const row of cases) {
  const got = sandbox.stripItemBatches(row.title);
  if (got !== row.plain) {
    console.error(row.title);
    console.error("  expected:", row.plain);
    console.error("  got:     ", got);
    failed += 1;
  }
}
const batches = [
  "Items 1–5: ink pages",
  "Items 13-17: draw 5 studies",
  "Items 28–30, evening apple studies: write titles and tags",
  "SK-001 Apple study: ink the page [[note]]",
];
for (const title of [...cases.map((row) => row.title), ...batches]) {
  const once = sandbox.batchDisplay(title);
  const twice = sandbox.batchDisplay(once.text);
  if (twice.text !== once.text) {
    console.error(title);
    console.error("  once:", once.text);
    console.error("  twice:", twice.text);
    failed += 1;
  }
}
if (failed) process.exit(1);
console.log(cases.length + " title cases ok");
