const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch();
 try {
  const page=await browser.newPage({timezoneId:'America/Merida'});
  await page.goto(process.env.OPTIMEZCLAS_URL||'http://localhost:8082');
  await page.waitForFunction(()=>state.scenario);
  await page.evaluate(async()=>{state.scenario=await api('/default');delete state.scenario.calendar_start;state.sid=null;state.scenarioTab='general';location.hash='escenario';render();});
  const original=await page.evaluate(()=>state.scenario.target);
  assert.equal(await page.locator('#project-target').isDisabled(),true);
  await page.locator('#project-calendar-start').fill('2026-12-01T08:00');await page.locator('#project-calendar-start').blur();
  assert.equal(await page.evaluate(()=>state.scenario.target),original);
  await page.locator('#project-target').fill('2026-12-02T09:30');await page.locator('#project-target').blur();
  assert.equal(await page.evaluate(()=>state.scenario.target),1530);
  await page.locator('#project-target').fill('2026-11-30T09:30');await page.locator('#project-target').blur();
  assert.equal(await page.evaluate(()=>state.scenario.target),1530);
  assert.equal(await page.locator('#project-target').inputValue(),'2026-12-02T09:30');
  await page.locator('#project-calendar-start').fill('2026-12-03T08:00');await page.locator('#project-calendar-start').blur();
  assert.equal(await page.locator('#project-target').inputValue(),'2026-12-04T09:30');
  await page.locator('#project-calendar-start').fill('');await page.locator('#project-calendar-start').blur();
  assert.equal(await page.locator('#project-target').isDisabled(),true);
  assert.equal(await page.evaluate(()=>state.scenario.target),1530);
  await page.locator('#project-calendar-start').fill('2026-12-03T08:00');await page.locator('#project-calendar-start').blur();
  await page.evaluate(()=>save());await page.reload();await page.waitForFunction(()=>state.scenario?.calendar_start);
  assert.equal(await page.evaluate(()=>state.scenario.target),1530);
  assert.equal(await page.locator('#project-target').inputValue(),'2026-12-04T09:30');
  console.log('Fecha del edificio: conversión, validación, cambio de inicio y persistencia OK');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
