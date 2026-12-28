// Chrome against the real launcher. The custom API fixture never leaves the browser.
// --public also checks the live, published upstream snapshot (requires internet).
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const port = process.argv.includes('--data') ? 8796 : 8795;
const base = `http://127.0.0.1:${port}`;
const id = 'TH19:WB:' + 'Ab_-'.repeat(8);
const fixture = {layoutId:id, objects:[{global_id:1000001,x:10,y:10},{global_id:1000004,x:4,y:4}]};

async function run() {
  const browser = await chromium.launch({channel:'chrome'});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:900}});
    page.setDefaultTimeout(18000);
    const errors = [], requests = [];
    page.on('pageerror', e => errors.push(e.message));
    let response;
    await page.route('https://layouts.invalid/**', async route => {
      requests.push(route.request());
      await route.fulfill({headers:{'Access-Control-Allow-Origin':base}, ...response});
    });
    await page.goto(base+'/?lang=zh-CN');
    const status = page.locator('#layout-link-status');
    const current = page.locator('#view-title');
    const choose = source => page.selectOption('#layout-source-mode',source);
    const submit = async (value, expected) => {
      await page.fill('#layout-link',value);
      await page.click('#layout-link-form button');
      await status.filter({hasText:expected}).waitFor();
    };
    await page.locator('#view-subtitle').filter({hasText:'个物件'}).waitFor();
    await page.click('#layout-link-panel summary');
    if (process.argv.includes('--public')) {
      await choose('upstream');
      const [res] = await Promise.all([
        page.waitForResponse(r=>r.url().endsWith('/examples/villages/th19-2f03efe41b696c5f.json')),
        submit('TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N', '500 个物件 · raw.githubusercontent.com'),
      ]);
      assert.equal(res.status(),200);
      assert.equal(await current.innerText(),'th19-2f03efe41b696c5f');
      console.log(`${port}: live GitHub example loaded`);
    }
    await choose('local');
    await submit(id,'本地未收录');
    const previous = await current.innerText();
    await choose('custom');
    await page.fill('#layout-endpoint','http://layouts.invalid/api');
    await submit(id,'请输入 HTTPS');
    await page.fill('#layout-endpoint','https://layouts.invalid/api');
    await submit('not-a-layout','请输入官方');
    assert.equal(requests.length,0);
    for (const [reply, error] of [
      [{status:404}, '此数据源未收录'], [{status:503}, '无法访问'],
      [{body:'<html></html>'}, '有效的 JSON'], [{body:'x'.repeat(2097153)}, '不能超过'],
      [{json:{...fixture,layoutId:id.toUpperCase()}}, '阵型 JSON 无效'],
      [{json:{...fixture,objects:[fixture.objects[0],fixture.objects[0]]}}, '阵型 JSON 无效'],
    ]) {
      response = reply;
      await submit(id,error);
      assert.equal(await current.innerText(),previous);
      assert.ok(await page.isHidden('#export-snapshot'));
    }
    response = {json:fixture};
    await submit('clashofclans://action=OpenLayout&id='+encodeURIComponent(id)+'&extra=ignored','WB · 2 个物件 · layouts.invalid');
    assert.equal(requests.length,7);
    for (const request of requests) {
      assert.equal(request.url(),'https://layouts.invalid/api?id='+encodeURIComponent(id));
      const headers = await request.allHeaders();
      for (const key of ['referer','cookie','authorization']) assert.ok(!headers[key]);
    }
    await page.reload();
    await page.setViewportSize({width:375,height:812});
    // matchMedia closes both drawers asynchronously after the viewport changes.
    await page.click('#toggle-village[aria-expanded="false"]');
    await page.click('#layout-link-panel summary');
    assert.equal(await page.inputValue('#layout-source-mode'),'local');
    await submit(id,'WB · 2 个物件 · 本地快照');
    assert.equal(requests.length,7);
    await choose('custom');
    assert.ok(await page.locator('#layout-link-panel').evaluate(e=>e.scrollWidth <= e.clientWidth+1));
    assert.deepEqual(errors,[]);
    console.log(`${port}: simulated custom HTTPS source, validation, local cache and narrow screen passed`);
  } finally { await browser.close(); }
}
run().catch(e=>{console.error(e); process.exitCode=1;});
