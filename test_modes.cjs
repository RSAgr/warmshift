// Optional UI regression test. Run with Node, jsdom and the local Python handler.
const { JSDOM } = require("jsdom");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");
const html = fs.readFileSync(__dirname + "/index.html", "utf8");
const start = Date.parse("2026-12-20T20:00:00+05:30");
let now = start - 60000,
  tick,
  win;
const errors = [];

function boot(saved) {
  const dom = new JSDOM(html, {
    runScripts: "dangerously",
    url: "http://localhost:8765/",
    beforeParse(w) {
      if (saved) w.localStorage.setItem("warmshift.desk.v2", JSON.stringify(saved));
      w.Date.now = () => now;
      w.setInterval = (fn) => {
        tick = fn;
      };
      w.scrollTo = () => {};
      w.confirm = () => true;
      w.addEventListener("error", (e) => errors.push(e.message));
      w.fetch = async (url, options) => {
        assert.equal(url, "/");
        const handler =
          "import json, sys; from lambda_function import handler; print(json.dumps(handler(dict(requestContext=dict(http=dict(method='POST')),body=sys.stdin.buffer.read().decode()))))";
        const result = JSON.parse(
          execFileSync(process.env.PYTHON || "python", ["-B", "-c", handler], {
            cwd: __dirname,
            input: options.body,
            encoding: "utf8",
          }),
        );
        return { ok: result.statusCode === 200, json: async () => JSON.parse(result.body) };
      };
    },
  });
  win = dom.window;
}
const $ = (id) => win.document.getElementById(id);
const click = (id) => $(id).click();
const change = (id, value) => {
  $(id).value = value;
  $(id).dispatchEvent(new win.Event("change", { bubbles: true }));
};
const snapshot = () => JSON.parse(win.localStorage.getItem("warmshift.desk.v2"));
const warning = () => $("reliefStatus").querySelector(".notice")?.textContent || "";
const arrival = () => win.document.querySelector("[data-confirm]");
const advance = (seconds) => {
  now = start + seconds * 1000;
  tick();
};
const settle = async () => {
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(errors, []);
  assert.equal($("status").textContent, "");
};

async function run() {
  boot();
  await settle();
  assert.equal($("plan").getAttribute("aria-pressed"), "true");
  const initial = snapshot();
  change("when", 19);
  assert.equal(arrival(), null);
  click("view");
  for (const name of initial.d.guards) {
    change("guard", name);
    assert.equal(warning(), "");
  }
  click("team");
  click("live");
  assert.equal(arrival(), null);
  advance(10);
  assert.equal($("when").value, "0");
  assert.doesNotMatch($("app").textContent, /overdue/i);
  advance(4 * 3600 - 1);
  assert.equal($("when").value, "7");
  change("when", 12);
  assert.equal(arrival(), null);
  click("now");
  advance(4 * 3600);
  assert.equal($("when").value, "8");
  assert.ok(arrival());
  assert.doesNotMatch($("app").textContent, /overdue/i);
  advance(6 * 3600 - 1);
  click("view");
  change("guard", "Guard 6");
  assert.match($("reliefStatus").textContent, /Relief expected/);
  advance(6 * 3600);
  assert.equal(warning(), "");
  advance(6 * 3600 + 1);
  assert.match(warning(), /Back gate.*02:00.*Guard 5/);
  change("when", 18);
  assert.match(warning(), /02:00/);
  for (const g of initial.d.guards.slice(0, 5)) {
    change("guard", g);
    assert.equal(warning(), "");
  }
  change("guard", "Guard 6");
  click("plan");
  assert.equal(warning(), "");
  click("live");
  assert.match(warning(), /02:00/);
  click("lang");
  assert.match(warning(), /पुष्टि में देरी/);
  click("lang");
  click("team");
  change("when", 11);
  assert.equal($("leave").disabled, true);
  click("now");
  arrival().click();
  const saved = snapshot();
  assert.equal(saved.locked, 13);
  win.close();
  boot(saved);
  assert.equal($("live").getAttribute("aria-pressed"), "true");
  click("view");
  assert.equal(warning(), "");
  assert.match($("reliefStatus").textContent, /Handover confirmed/);
  advance(10 * 3600);
  assert.equal(warning(), "");
  assert.match($("app").textContent, /ended/);
  click("team");
  assert.equal(arrival(), null);
  win.close();
  // Old browser snapshots have no mode. Never opt them into monitoring.
  delete saved.live;
  now = start + (6 * 3600 + 10) * 1000;
  boot(saved);
  assert.equal($("plan").getAttribute("aria-pressed"), "true");
  assert.equal(arrival(), null);
  click("live");
  advance(6 * 3600 + 1805);
  click("view");
  assert.equal(warning(), "");
  win.close();
  // Optional vacancy has no scheduled replacement to confirm.
  now = start + 6 * 3600000 + 1000;
  initial.live = true;
  initial.guard = "Guard 6";
  initial.out.slots[12].duty["Guard 5"] = null;
  initial.out.slots[12].unmanned = [1];
  boot(initial);
  click("view");
  assert.equal(warning(), "");
  assert.deepEqual(errors, []);
  console.log(
    "Passed planning, live timing, midnight, guard isolation, Hindi, confirmation, reload and shift end.",
  );
}
run()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(() => win?.close());
