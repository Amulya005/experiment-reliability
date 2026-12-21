import { test, expect, Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';

const audit = (page: Page) => page.getByRole('button', {name:/Run experiment audit/});
const example = (page: Page, name: string) => page.getByRole('button', {name:new RegExp(name)});
const upload = (page: Page, csv: string, name='experiment.csv') =>
  page.locator('input[type=file]').setInputFiles({name, mimeType:'text/csv', buffer:Buffer.from(csv)});
const shot = async (page: Page, name: string) => {
  if (process.env.CAPTURE_DEMOS)
    await page.screenshot({path:'../docs/screenshots/'+name+'.png', animations:'disabled'});
};
async function run(page: Page) {
  const pending = page.waitForResponse(r=>r.url().includes('/api/audit?'));
  await audit(page).click();
  const response = await pending;
  const data = await response.json();
  expect(response.status(), JSON.stringify(data.detail)).toBe(200);
  await expect(page.locator('.results')).toBeVisible();
  return data;
}
test.afterEach(async ({page}) => {
  await expect(page.locator('body')).not.toContainText(/[\u00c2\u00ce\ufffd]/);
});
test.beforeEach(async ({page}) => {
  page.on('pageerror', e=>{throw e});
  await page.goto('/');
  await expect(page.getByText('API online')).toBeVisible();
});
test('startup, keyboard example, A/B interval and report download', async ({page})=>{
  console.log('navigation_ms', await page.evaluate(()=>performance.getEntriesByType('navigation')[0].duration));
  await expect(audit(page)).toBeDisabled();
  await shot(page,'workspace');
  const healthy = example(page,'Healthy A/B');
  await healthy.focus();
  await page.keyboard.press('Enter');
  const data = await run(page);
  expect(data.overall_status).toBe('no_major_issues_detected');
  expect(data.rows_received).toBe(200);
  await expect(page.locator('footer')).toContainText('Experiment Reliability | Experimentation Analytics Platform');
  await expect(page.locator('.finding-list')).not.toContainText(/\d+\.\d*0%/);
  await expect(page.locator('.interval svg')).toHaveAccessibleName(/Treatment minus control/);
  await shot(page,'audit');
  const download = page.waitForEvent('download');
  await page.getByText('Export JSON').click();
  const saved = JSON.parse(await readFile(await (await download).path(),'utf8'));
  expect(saved.findings).toEqual(data.findings);
  expect(saved.reproducibility_manifest.dataset_sha256).toBe(data.reproducibility_manifest.dataset_sha256);
});
for (const [name,id] of [['Allocation mismatch','SRM'],['Exposure mismatch','ASSIGNMENT_EXPOSURE'],['Missing outcomes','DIFFERENTIAL_MISSING']]) {
  test(name,async ({page})=>{
    await example(page,name).click();
    const data = await run(page);
    expect(data.findings.some(f=>f.id.includes(id)&&f.detected),JSON.stringify(data.findings.map(f=>f.id))).toBeTruthy();
    await expect(page.locator('.pill.flagged').first()).toBeVisible();
    if (id==='DIFFERENTIAL_MISSING') {
      expect(data.missing_outcomes).toBe(40);
      await expect(page.locator('.sensitivity-grid')).toBeVisible();
    }
  });
}
test('blocked comparisons and confidence level',async ({page})=>{
  await example(page,'Three-arm experiment').click();
  await page.getByLabel(/Significance level/).selectOption('0.01');
  const result = (await run(page)).multi_arm_analysis;
  expect(result.omnibus.method).toBe('stratified_wald_omnibus');
  await expect(page.getByText('Stratified Wald 99% CI')).toBeVisible();
  await expect(page.locator('.interval')).toHaveCount(2);
  await shot(page,'blocked');
});
test('rare-event warnings and sharp-null Monte Carlo',async ({page})=>{
  await example(page,'Rare conversions').click();
  const result=(await run(page)).multi_arm_analysis;
  expect(result.omnibus.reliability.status).toBe('caution');
  expect(result.randomization_inference.reliability.target).toBe('fisher_sharp_null');
  await expect(page.locator('.multi-arm-results').getByText(/reject too often/)).toBeVisible();
  await expect(page.getByText('Conditional randomization p-value')).toBeVisible();
  await expect(page.getByRole('note')).toContainText('Omnibus inference: caution');
  await shot(page,'rare');
});
test('demo library follows the explicit dataset configuration',async ({page})=>{
  if (process.env.E2E_HILLSTROM !== '1') {
    await expect(page.locator('.examples button')).toHaveCount(6);
    await expect(example(page,'Hillstrom email study')).toHaveCount(0);
    expect((await page.request.get('/api/examples/hillstrom')).status()).toBe(404);
    return;
  }
  await expect(page.locator('.examples button')).toHaveCount(7);
  await example(page,'Hillstrom email study').click();
  const result=await run(page);
  expect(result.rows_received).toBe(64000);
  expect(result.multi_arm_analysis.control_arm).toBe('No E-Mail');
});
test('invalid file, malformed schema, valid CSV and changed settings',async ({page})=>{
  await upload(page,'wrong','bad.txt');
  await expect(page.getByRole('alert')).toContainText('.csv');
  await upload(page,'assigned_treatment,converted\n1,9\n0,1');
  await audit(page).click();
  await expect(page.getByRole('alert')).toContainText('converted');
  await upload(page,'assigned_treatment,converted\n0,1\n0,0\n1,1\n1,0');
  expect((await run(page)).rows_received).toBe(4);
  await page.getByLabel(/Significance level/).selectOption('0.10');
  await expect(page.locator('.results')).toHaveCount(0);
});
for (const status of ['degenerate','unavailable']) {
  test('CSV with '+status+' inference',async ({page})=>{
    await page.getByLabel('Experiment design').selectOption('multi-arm');
    await page.getByLabel('Control arm label').fill('C');
    await page.getByLabel('Randomization design').selectOption('blocked_fixed_size');
    const rows=['C','A','B'].flatMap(a=>Array(a==='C'&&status==='unavailable'?1:2).fill(a+',X,0'));
    await upload(page,'assigned_arm,stratum,converted\n'+rows.join('\n'));
    const result=(await run(page)).multi_arm_analysis;
    expect(result.omnibus.reliability.status).toBe(status);
    await expect(page.locator('.multi-arm-results .metric strong').first()).toHaveText('Unavailable');
  });
}
test('busy state and recovery from upstream failure',async ({page})=>{
  await example(page,'Healthy A/B').click();
  let release: ()=>void;
  const pending = new Promise<void>(resolve=>{release=resolve});
  await page.route('**/api/audit?*',async route=>{
    await pending;
    await route.fulfill({status:503,body:'Unavailable'});
  },{times:1});
  await audit(page).click();
  await expect(page.getByRole('button',{name:/Analyzing/})).toBeDisabled();
  release!();
  await expect(page.getByRole('alert')).toContainText('503');
  await run(page);
});
test('mobile demo and results fit viewport',async ({page})=>{
  await page.setViewportSize({width:390,height:844});
  await example(page,'Three-arm experiment').click();
  await run(page);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await shot(page,'mobile');
});

test('invalid allocation JSON does not leave the form busy', async ({page})=>{
  await example(page,'Healthy A/B').click();
  await page.getByLabel('Randomization design').selectOption('stratified_independent');
  await page.getByLabel(/Planned treatment shares/).fill('{');
  await audit(page).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(audit(page)).toBeEnabled();
  await page.getByLabel('Randomization design').selectOption('independent');
  await run(page);
});

test('one-click demo matches the API and supports keyboard disclosure',async ({page})=>{
  const response=page.waitForResponse(r=>r.url().includes('/api/audit?'));
  await page.getByRole('button',{name:'Try Live Demo'}).press('Enter');
  const report=await (await response).json();
  const a=report.inference;
  const kpi=(label:string)=>page.locator('.kpis .metric').filter({hasText:label}).locator('strong');
  await expect(kpi('Participants')).toHaveText(report.rows_received.toLocaleString('en-US'));
  await expect(kpi('Control conversion')).toHaveText((100*a.control_rate).toFixed(2)+'%');
  await expect(kpi('Treatment conversion')).toHaveText((100*a.treatment_rate).toFixed(2)+'%');
  await expect(kpi('Absolute effect')).toHaveText('+'+(100*a.complete_case_effect).toFixed(2)+' pp');
  await expect(kpi('Relative observed lift')).toHaveText('+'+(100*a.complete_case_effect/a.control_rate).toFixed(2)+'%');
  await expect(kpi('P-value')).toHaveText(a.p_value.toPrecision(3));
  await expect(page.locator('.interpret')).toContainText('does not establish equivalence');
  await page.locator('summary').filter({hasText:'Participant integrity'}).press('Enter');
  await expect(page.getByText(report.reproducibility_manifest.dataset_sha256,{exact:true})).toBeVisible();
  for(const [width,height] of [[1920,1080],[1440,900],[1366,768],[1024,768],[768,1024],[390,844]]){
    await page.setViewportSize({width,height});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    expect(await page.locator('.kpis').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(width>950?4:2);
  }
});
test('zero control rate never produces numeric relative lift',async ({page})=>{
  await upload(page,'assigned_treatment,converted\n0,0\n0,0\n1,1\n1,0');
  const data=await run(page);
  expect(data.inference.control_rate).toBe(0);
  await expect(page.locator('.kpis')).toContainText('Undefined');
  await expect(page.locator('.results')).not.toContainText(/NaN|Infinity/);
});
test('missingness comparison and prioritized findings',async ({page})=>{
  await example(page,'Missing outcomes').click();
  const data=await run(page);
  await expect(page.locator('.charts figure')).toHaveCount(3);
  await expect(page.locator('.kpis')).toContainText((100*data.missing_outcomes/data.rows_received).toFixed(2)+'%');
  await expect(page.locator('.finding').first().locator('.pill')).toContainText('Flagged');
  await page.locator('.finding summary').first().press('Space');
  await expect(page.locator('.finding').first()).toContainText('Recommended action');
});
