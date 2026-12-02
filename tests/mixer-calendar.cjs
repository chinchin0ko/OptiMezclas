const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch();const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());try{
 await page.goto(process.env.OPTIMEZCLAS_URL||'http://localhost:8083');await page.waitForFunction(()=>state.scenario);
 await page.evaluate(async()=>{state.scenario=await api('/default');state.sid=null;state.scenarioTab='general';location.hash='escenario';render();});
 await page.locator('.advanced-settings summary').click();assert.equal(await page.locator('#mixer-start-date').isDisabled(),true);
 await page.locator('#project-calendar-start').fill('2026-12-01T08:00');await page.locator('#project-calendar-start').blur();
 assert.equal(await page.locator('#mixer-start-date').inputValue(),'2026-12-01T08:00');assert.equal(await page.locator('#mixer-end-date').inputValue(),'2026-12-02T08:00');
 await page.locator('#mixer-start-date').fill('2026-12-01T09:30');await page.locator('#mixer-start-date').blur();
 await page.locator('#mixer-end-date').fill('2026-12-01T17:00');await page.locator('#mixer-end-date').blur();
 assert.deepEqual(await page.evaluate(()=>[state.scenario.mixer.start,state.scenario.mixer.end]),[90,540]);
 await page.locator('#mixer-end-date').fill('2026-12-01T09:00');await page.locator('#mixer-end-date').blur();assert.equal(await page.locator('#mixer-end-date').inputValue(),'2026-12-01T17:00');
 await page.locator('#mixer-start-date').fill('2026-11-30T09:00');await page.locator('#mixer-start-date').blur();assert.equal(await page.locator('#mixer-start-date').inputValue(),'2026-12-01T09:30');
 await page.locator('#project-calendar-start').fill('2026-12-03T08:00');await page.locator('#project-calendar-start').blur();assert.equal(await page.locator('#mixer-start-date').inputValue(),'2026-12-03T09:30');
 await page.evaluate(()=>save());await page.reload();await page.waitForFunction(()=>state.scenario);assert.deepEqual(await page.evaluate(()=>[state.scenario.mixer.start,state.scenario.mixer.end]),[90,540]);
 assert.deepEqual(errors,[]);console.log('Calendario de mezcladoras: conversión, validación, referencia compartida y persistencia OK');
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exit(1)});
