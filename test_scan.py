"""Integration test of the scanner in a local mocked version of the market DOM."""
import shutil
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright

FIXTURE = """
<div id="mk-top">Live <span>Updated 4 seconds ago.</span></div>
<div id="mk-items"><table><tbody id="items">
<tr class="mk-row" aria-expanded="false"><td class="mk-c-item"><b>Sand</b></td></tr>
<tr class="mk-row" aria-expanded="false"><td class="mk-c-item"><b>Bone</b></td></tr>
<tr class="mk-row" aria-expanded="false"><td class="mk-c-item"><b>Sugar</b></td></tr>
</tbody></table></div>
<script>
for(const row of document.querySelectorAll('.mk-row')){
  row.addEventListener('click',()=>{
    for(const d of document.querySelectorAll('.detail')) d.remove();
    for(const r of document.querySelectorAll('.mk-row')) r.setAttribute('aria-expanded','false');
    row.setAttribute('aria-expanded','true');
    const item=row.innerText;
    const detail=document.createElement('tr');detail.className='detail';
    const td=document.createElement('td');
    if(item==='Bone') td.innerHTML='<h4>Shops trading Bone</h4><p>No shops currently listed.</p>';
    else td.innerHTML='<h4>Shops trading '+item+'</h4><table class="mk-shops"><tr><th>Shop</th><th>Region</th><th>Doing</th><th>Deals</th><th>Price each</th><th>Stock</th><th>Status</th></tr><tr><td>'+(item==='Sand'?'OtherShop':'North_Heal')+'</td><td>Ardveil</td><td>Selling</td><td>8 for 1 coin</td><td>0.1</td><td>1,028</td><td>Open</td></tr></table>';
    detail.append(td);row.after(detail);
  });
}
</script>
"""
class ScannerIntegration(unittest.TestCase):
    def test_reads_all_items_and_actual_goods(self):
        with sync_playwright() as p:
            executable=shutil.which("chromium")
            try:
                browser=p.chromium.launch(headless=True, **({"executable_path": executable} if executable else {}))
            except Exception:
                self.skipTest("No Playwright Chromium installed")
            try:
                page=browser.new_page()
                page.set_content(FIXTURE)
                result=page.evaluate(Path(__file__).with_name("scan.js").read_text())
                self.assertEqual(result["scanned_items"],3)
                self.assertEqual(result["failures"],[])
                self.assertEqual(len(result["rows"]),2)
                self.assertEqual(result["rows"][1]["name"],"North_Heal")
                self.assertEqual(result["rows"][1]["good"],"Sugar")
                self.assertEqual(result["rows"][1]["stock"],"1,028")
            finally:
                browser.close()

if __name__=="__main__":
    unittest.main()
