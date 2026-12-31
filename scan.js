// Runs on the public, rendered market page. Never accesses the game client.
async () => {
  const clean = s => (s || "").trim();
  const statusText = () => clean(document.querySelector("#mk-top")?.innerText).slice(0,250);
  const items = () => [...document.querySelectorAll("#mk-items tr.mk-row")]
    .map(row => clean(row.querySelector(".mk-c-item b")?.innerText)).filter(Boolean);
  const initialStatus = statusText();
  if (!/^Live\b/i.test(initialStatus)) throw new Error("Market not live: " + initialStatus);
  const names = [...new Set(items())];
  if (!names.length) throw new Error("No market items found");
  const results = [];
  const failures = [];
  const rowFor = name => [...document.querySelectorAll("#mk-items tr.mk-row")]
    .find(r => clean(r.querySelector(".mk-c-item b")?.innerText) === name);
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  for (const item of names) {
    let row = rowFor(item);
    if (!row) { failures.push(item + ": item row disappeared"); continue; }
    if (row.getAttribute("aria-expanded") !== "true") row.click();
    let detail, table, heading;
    for (let attempt=0; attempt<12; attempt++) {
      row = rowFor(item);
      detail = row?.nextElementSibling;
      if (row?.getAttribute("aria-expanded") === "true" && detail && !detail.classList.contains("mk-row")) {
        heading = [...detail.querySelectorAll("h4")].find(h=>clean(h.innerText).startsWith("Shops trading"));
        table = detail.querySelector("table.mk-shops");
        if (table || heading) break;
      }
      await pause(50);
    }
    if (!table) {
      // A trading-history item can have no currently configured shops.
      // Only treat it as empty if the details explicitly say so.
      const detailText = clean(detail?.innerText);
      if (!/no (?:current(?:ly)? |active |open |listed )?shops?\b/i.test(detailText)) {
        failures.push(item + ": shop table unavailable");
      }
    } else {
      const tableRows = [...table.rows];
      const header = [...(tableRows[0]?.cells || [])].map(c=>clean(c.innerText).toLowerCase());
      const required = ["shop","region","doing","deals","stock","status"];
      if (!required.every(key=>header.includes(key))) {
        failures.push(item + ": unrecognized shop table columns");
      } else {
        for (const tr of tableRows.slice(1)) {
          const values = [...tr.cells].map(c=>clean(c.innerText));
          if (values.length < header.length) continue;
          const val = key => values[header.indexOf(key)];
          if (!val("shop")) continue;
          results.push({name:val("shop"),region:val("region"),mode:val("doing"),
            deals:val("deals"),stock:val("stock"),status:val("status"),good:item});
        }
      }
    }
    // Yield to the page so its normal updates can run.
    await pause(0);
  }
  const finalStatus = statusText();
  if (!/^Live\b/i.test(finalStatus)) throw new Error("Market stopped being live: " + finalStatus);
  if (!results.length) throw new Error("No shop records collected");
  return {rows:results, failures, scanned_items:names.length, status:finalStatus.split("\n")[0]};
}
