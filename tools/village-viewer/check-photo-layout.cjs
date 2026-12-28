// Use a real screenshot of the running native viewer as a reproducible benchmark.
// This is not evidence of accuracy on a screenshot from the official game.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const base='http://127.0.0.1:8795';
async function main(){
  const browser=await chromium.launch({channel:'chrome'});
  try {
    const page=await browser.newPage({viewport:{width:2400,height:1700}});
    page.setDefaultTimeout(35000);
    const errors=[];
    page.on('pageerror',e=>{console.error(e); errors.push(e.message)});
    page.on('request',r=>{if(!r.url().startsWith(base+'/') && !r.url().startsWith('blob:')) errors.push(r.url())});
    await page.goto(base+'/?lang=zh-CN');
    await page.locator('#view-subtitle').filter({hasText:'个物件'}).waitFor();
    await page.click('#layout-link-panel summary');
    const id='TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N';
    await page.fill('#layout-link',id);
    const pending=page.waitForResponse(r=>r.url().includes('/api/scene') && r.request().postDataJSON().th===19);
    await page.click('#layout-link-form button');
    const truth=(await (await pending).json()).objects;
    await page.locator('#layout-link-status').filter({hasText:'500 个物件'}).waitFor();
    assert.equal(await page.getAttribute('#game-layout','href'),'https://link.clashofclans.com/en?action=OpenLayout&id='+encodeURIComponent(id));
    await page.evaluate(()=>{for(const id of ['show-grid','show-animations']) {const e=document.getElementById(id);if(e.checked)e.click()}});
    await page.waitForLoadState('networkidle');
    await page.locator('#view-message').waitFor({state:'hidden'});
    const board=page.locator('#board');
    const corners=await board.evaluate(el=>{
      const bar=document.querySelector('.map-toolbar'),footer=document.querySelector('.viewport-footer');
      const w=el.clientWidth,h=el.clientHeight,top=bar.offsetTop+bar.offsetHeight+4;
      const bottom=getComputedStyle(footer).getPropertyValue('--side-tools')?h-5:footer.offsetTop-8;
      const scale=Math.min((w-124)/2400,(bottom-top)/1881),cy=(top+bottom)/2+17.5*scale;
      return [[.5,(cy-792*scale)/h],[.5+1056*scale/w,cy/h],[.5,(cy+792*scale)/h]];
    });
    const buffer=await board.screenshot();
    const canvas=page.locator('#photo-canvas');
    const status=page.locator('#photo-status');
    const upload=async buffer=>{
      const [chooser]=await Promise.all([page.waitForEvent('filechooser'),page.click('#photo-start')]);
      await chooser.setFiles({name:'board.png',mimeType:'image/png',buffer});
      await canvas.waitFor();
      await page.waitForFunction(()=>document.querySelector('#photo-dialog').getAnimations().every(a=>a.playState==='finished'));
    };
    const clickAt=async (x,y)=>{
      const box=await canvas.boundingBox();
      await page.mouse.click(box.x+x*box.width,box.y+y*box.height);
    };
    // The matcher must not substitute an existing snapshot for a blank screenshot.
    const blank=await page.evaluate(()=>{
      const c=document.createElement('canvas');
      c.width=1200;c.height=1100;
      const ctx=c.getContext('2d');
      ctx.fillStyle='#808080';ctx.fillRect(0,0,c.width,c.height);
      return c.toDataURL().split(',')[1];
    });
    await upload(Buffer.from(blank,'base64'));
    for(const p of corners) await clickAt(...p);
    await page.click('#photo-scan');
    await status.filter({hasText:'匹配物件不足'}).waitFor();
    assert.ok(await page.isDisabled('#photo-export'));
    assert.ok(await page.isDisabled('#photo-edit'));
    await page.click('#photo-close');
    await upload(buffer);
    for(const p of [...corners].reverse()) await clickAt(...p);
    assert.ok(await page.isDisabled('#photo-scan'));
    await page.click('#photo-reset');
    for(const p of corners) await clickAt(...p);
    assert.equal(await page.inputValue('#photo-th'),'19');
    await page.click('#photo-scan');
    await status.filter({hasText:/估算|无法处理|匹配物件不足/}).waitFor();
    assert.ok(await page.isEnabled('#photo-export'),await status.innerText());
    if(process.env.PHOTO_CHECK_DIR) await page.locator('#photo-dialog').screenshot({path:process.env.PHOTO_CHECK_DIR+'/photo-dialog.png'});
    const downloadDraft=async()=>{
      const [download]=await Promise.all([page.waitForEvent('download'),page.click('#photo-export')]);
      return JSON.parse(await fs.readFile(await download.path(),'utf8'));
    };
    const draft=await downloadDraft();
    assert.equal(draft.format,'clash-playground-village');
    assert.match(draft.name,/截图估算/);
    assert.ok(!draft.source_resolution);
    const items=draft.boards[0].items;
    const matches=items.filter(p=>truth.some(o=>o.x===p.x+3 && o.y===p.y+3 && o.name===p.key));
    const levels=matches.filter(p=>truth.some(o=>o.x===p.x+3 && o.y===p.y+3 && o.name===p.key && o.level===p.level));
    console.log({source:'8795 viewer screenshot',total:truth.length,estimated:items.length,correctTypeAndTile:matches.length,alsoSameLevel:levels.length});
    assert.equal(truth.length,500);
    assert.ok(matches.length>=300 && matches.length/items.length>.94);
    assert.ok(matches.some(p=>p.key==='Town Hall'));
    assert.ok(matches.some(p=>p.key==='Wall'));
    assert.ok(matches.some(p=>truth.some(o=>o.kind==='trap' && o.name===p.key)));
    await page.locator('#photo-score').press('End');
    assert.ok(await page.isDisabled('#photo-export'));
    await page.click('#photo-hall');
    const hall=truth.find(o=>o.name==='Town Hall');
    await clickAt(.5+(hall.x-hall.y)*(corners[1][0]-.5)/44,
      corners[1][1]+(hall.x+hall.y-46)*(corners[2][1]-corners[1][1])/44);
    await page.locator('#photo-score').press('Home');
    const manual=(await downloadDraft()).boards[0].items;
    assert.deepEqual(manual.filter(p=>p.key==='Town Hall'),[{key:'Town Hall',x:hall.x-3,y:hall.y-3,level:19}]);
    assert.ok(manual.length>=items.length);
    assert.equal(await page.evaluate(id=>localStorage.getItem('playground:open-layout:'+id),id),null);
    await page.setViewportSize({width:375,height:812});
    assert.ok(await page.locator('#photo-dialog').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
    await page.click('#photo-edit');
    await page.waitForURL('**/village-editor?*');
    await page.waitForFunction(name=>document.querySelector('#name')?.value===name,draft.name);
    assert.deepEqual(errors,[]);
    console.log('8795: calibration, local scan, draft JSON, manual hall, narrow screen and editor transfer OK');
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
