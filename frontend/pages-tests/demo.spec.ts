import { test, expect } from '@playwright/test';
import { readFile, readdir } from 'node:fs/promises';

const names = ['healthy','allocation','exposure','missing','multi','rare'];
const repo = 'https://github.com/Amulya005/experiment-reliability';
const percent = (n:number) => (100*n).toFixed(2)+'%';

test('only the static site and six simulation reports ship', async () => {
  const root = 'dist-pages';
  expect((await readdir(root)).sort()).toEqual(['assets','index.html','reports']);
  expect((await readdir(root+'/reports')).sort()).toEqual(names.map(n=>n+'.json').sort());
  const assets = await readdir(root+'/assets');
  expect(assets).toHaveLength(2);
  for (const name of assets) expect(name).toMatch(/^index-[\w-]+\.(css|js)$/);
  for (const path of ['index.html', ...assets.map(f=>'assets/'+f), ...names.map(n=>'reports/'+n+'.json')]) {
    expect(await readFile(root+'/'+path,'utf8')).not.toMatch(/localhost|127\.0\.0\.1|hillstrom|\/api\//i);
  }
});

test('all scenarios match Python outputs without API or external requests', async ({page,baseURL},info)=>{
  const errors:string[]=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('response',r=>{if (r.status()>=400) errors.push(r.url())});
  page.on('requestfailed',r=>errors.push(r.url()));
  await page.route('**/*',route=>{
    const url=route.request().url();
    if (!url.startsWith(baseURL!) || url.includes('/api/')) {
      errors.push(url);
      return route.abort();
    }
    return route.continue();
  });
  await page.goto('./');
  await expect(page.locator('.scenarios button')).toHaveCount(6);
  await expect(page.locator('input,select,textarea')).toHaveCount(0);
  await expect(page.locator('.hero')).toContainText('Precomputed simulation');
  for (const [index,name] of names.entries()) {
    const source=await readFile('pages-data/'+name+'.json','utf8');
    const data=JSON.parse(source);
    expect(data.file_name).toBe('simulated-'+name+'.csv');
    if (index) await page.locator('.scenarios button').nth(index).press('Enter');
    const results=page.locator('#results');
    await expect(results.locator('h2').first()).toHaveText(await page.locator('.scenarios button span').nth(index).evaluate(el=>el.firstChild!.textContent!));
    const metric=(label:string)=>results.locator('.kpis .metric').filter({hasText:label}).locator('strong');
    await expect(metric('Participants')).toHaveText(String(data.rows_received));
    await expect(metric('Missing outcome rate')).toHaveText(percent(data.missing_outcomes/data.rows_received));
    const multi=data.multi_arm_analysis;
    if (multi) {
      await expect(metric('Omnibus p-value')).toHaveText(multi.omnibus.p_value.toPrecision(3));
      await expect(results.locator('.interval')).toHaveCount(multi.planned_control_comparisons.length);
    } else {
      const a=data.inference;
      await expect(metric('Control conversion')).toHaveText(percent(a.control_rate));
      await expect(metric('Treatment conversion')).toHaveText(percent(a.treatment_rate));
      await expect(metric('P-value')).toHaveText(a.p_value.toPrecision(3));
    }
    await expect(results.locator('.finding')).toHaveCount(data.findings.length);
    await expect(results.locator('.pill.flagged')).toHaveCount(data.detected_finding_count);
    if(name==='missing') await expect(results.locator('.sensitivity-grid')).toBeVisible();
    if(name==='rare') {
      await expect(results.getByRole('note')).toContainText('caution');
      await expect(results.getByText('Conditional randomization p-value').locator('..')).toContainText(multi.randomization_inference.p_value.toPrecision(3));
    }
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
    if (index===0) await page.screenshot({path:info.outputPath('overview.png')});
    await results.locator('.finding summary').first().press('Enter');
    await expect(results.locator('.finding details').first()).toHaveAttribute('open','');
    const pending=page.waitForEvent('download');
    await page.getByText('Export JSON').click();
    expect(await readFile(await (await pending).path(),'utf8')).toBe(source);
    await page.getByText('Change scenario').click();
  }
  await page.locator('#methods summary').click();
  await expect(page.locator('#methods p')).toContainText('weak-null');
  for (const href of await page.locator('a').evaluateAll(links=>links.map(a=>a.getAttribute('href')!))) {
    if(href.startsWith('#')) await expect(page.locator(href)).toHaveCount(1);
    else expect([repo,repo+'#try-it-locally','/experiment-reliability/reports/rare.json']).toContain(href);
  }
  expect(errors).toEqual([]);
});
