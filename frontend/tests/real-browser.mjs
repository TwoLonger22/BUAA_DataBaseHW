import { exerciseExplore } from './explore.mjs';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { chromium } from 'playwright';

const url = process.env.SMOKE_URL;
const order = process.env.SMOKE_ORDER_ID;
if (!url || !order)
  throw new Error('请使用 python -m pytest -s frontend/tests，在独立副本中运行。');
const systemChrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const executablePath =
  process.env.CHROME_BIN || (existsSync(systemChrome) ? systemChrome : undefined);
const browser = await chromium.launch({ executablePath, headless: true });
const page = await browser.newPage({
  viewport: { width: 1480, height: 960 },
  acceptDownloads: true,
});
page.setDefaultTimeout(12000);
const errors = [],
  imageFailures = [],
  expectedHttp = [];
const pathFor = (r) => new URL(r.url()).pathname;
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => {
  if (m.type() !== 'error') return;
  const message = m.text();
  if (message.includes('409') && m.location().url.includes('/dispatch')) expectedHttp.push(message);
  else errors.push(message + ' ' + m.location().url);
});
page.on('response', (r) => {
  if (r.request().resourceType() === 'image' && r.status() >= 400) imageFailures.push(r.url());
});
const apiResult = (suffix, method = 'GET') =>
  page.waitForResponse((r) => pathFor(r) === '/api/v1' + suffix && r.request().method() === method);
async function data(promise) {
  const response = await promise;
  assert.ok(response.ok(), response.url() + ' returned ' + response.status());
  return (await response.json()).data;
}
async function openRoute(route) {
  await page.goto(url + route, { waitUntil: 'domcontentloaded' });
}
async function login(role) {
  const toggle = page.getByTitle('切换账号').first();
  if (await toggle.count()) await toggle.click();
  else await page.getByRole('button', { name: '登录 / 注册', exact: true }).click();
  const result = apiResult('/auth/login', 'POST');
  await page.getByRole('button', { name: role + '一键登录', exact: true }).click();
  await data(result);
  await page.getByRole('dialog').waitFor({ state: 'hidden' });
}
async function checkLayout(view) {
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 940 });
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth + 1, null, {
      timeout: 3000,
    });
    await page.screenshot({
      path: path.join(process.env.SMOKE_OUTPUT, view + '-' + width + '.png'),
    });
  }
  await page.setViewportSize({ width: 1480, height: 960 });
}
try {
  const hp = apiResult('/explore/home');
  await openRoute('/');
  const home = await data(hp);
  const scene = home.featured_scenes.find((s) => s.anime_frame_url && s.cover_img_url);
  assert.ok(scene);
  await page.locator('main img').first().waitFor();
  await login('游客');
  await exerciseExplore(page, url, scene);
  const input = page.getByPlaceholder('搜索作品、地标、机位');
  const found = apiResult('/search');
  await input.fill('灌篮');
  await input.press('Enter');
  assert.ok((await data(found)).works.length);
  await page.getByRole('link').filter({ hasText: '灌篮' }).first().waitFor();
  await openRoute('/spots/' + scene.spot_id + '?scene=' + scene.ws_id);
  const slider = page.getByRole('slider', { name: '原画与实景对比比例' });
  await slider.focus();
  await slider.press('ArrowRight');
  assert.ok(Number(await slider.inputValue()) > 50);
  await page.waitForFunction(
    () =>
      [...document.querySelectorAll('.frame-compare img')].filter(
        (i) => i.complete && i.naturalWidth > 0,
      ).length >= 2,
  );
  await openRoute('/works/' + scene.work_id);
  await page.locator('main h1').first().waitFor();
  await openRoute('/routes');
  await page
    .locator('main')
    .getByRole('heading', { name: /巡礼路线/ })
    .first()
    .waitFor();
  await openRoute('/compare');
  await page.getByRole('checkbox').nth(0).check();
  await page.getByRole('checkbox').nth(1).check();
  const compared = apiResult('/compare/routes', 'POST');
  await page.getByRole('button', { name: /开始对比/ }).click();
  const comparedRoutes = await data(compared);
  assert.equal(comparedRoutes.length, 2);
  assert.ok(comparedRoutes.every((route) => 'positive_rating_rate' in route));
  await page.locator('.b-compare table tbody th').filter({ hasText: '旅拍好评率' }).waitFor();
  await openRoute('/workspace');
  await page.getByRole('heading', { name: '旅拍工作台' }).waitFor();
  await login('摄影师');
  await page.getByRole('heading', { name: '摄影师工作台' }).waitFor();
  await login('管理员');
  await openRoute('/admin/analytics');
  const associations = page.getByRole('combobox', { name: '关联统计指标' });
  await associations.waitFor();
  const visits = apiResult('/analytics/associations');
  await associations.selectOption('checkins');
  assert.ok((await data(visits)).ranking[0].checkin_count > 0);
  await associations.waitFor();
  await checkLayout('analytics');
  for (const country of ['中华人民共和国', '日本']) {
    const regionNames = JSON.parse(process.env.SMOKE_REGIONS)[country];
    assert.equal(regionNames.length, 4);
    for (const [i, name] of regionNames.entries()) {
      const table = page.locator('.drill-table');
      const select = table.getByRole('button', { name, exact: true });
      await select.waitFor();
      const drill = page.waitForResponse(
        (r) =>
          pathFor(r) === '/api/v1/analytics/drilldown' &&
          new URL(r.url()).searchParams.has('parent_region_id'),
      );
      await select.click();
      const d = await data(drill);
      assert.equal(d.breadcrumb.at(-1).region_name, name);
      assert.equal(d.breadcrumb.length, i + 1);
      const next = d.items.find((r) => r.total_revenue > 0 && r.checkin_count > 0);
      assert.ok(next, name + ' 应有取景地、打卡、订单和营收');
      if (i === 3) {
        assert.equal(next.kind, 'spot');
        await table.getByRole('link', { name: next.spot_name, exact: true }).first().waitFor();
        console.log(
          '行政区钻取',
          [...d.breadcrumb.map((r) => r.region_name), next.spot_name].join(' → '),
          next.checkin_count + ' 次打卡',
          next.order_count + ' 笔订单',
          '¥' + next.total_revenue,
        );
      }
    }
    await page.getByRole('button', { name: '全部地区', exact: true }).click();
  }
  await openRoute(
    '/admin/operations?tab=orders&status=APPROVED_WAIT_DISPATCH&page=' +
      process.env.SMOKE_ORDER_PAGE,
  );
  const row = page.locator('[data-order-id="' + order + '"]');
  await row.getByRole('button', { name: '指派摄影师' }).click();
  const candidates = page.waitForResponse(
    (r) =>
      pathFor(r) === '/api/v1/admin/orders/' + order + '/candidate-photographers' &&
      new URL(r.url()).searchParams.get('include_conflicted') === 'true',
  );
  await page.getByRole('checkbox', { name: /显示档期冲突摄影师/ }).check();
  const busy = (await data(candidates)).items.find((p) => p.is_conflicted);
  assert.ok(busy?.conflict_windows.length);
  const busyCard = page.locator('[data-photographer-id="' + busy.photographer_id + '"]');
  const windowStart = busy.conflict_windows[0].shoot_start_time.slice(0, 16).replace('T', ' ');
  const windowEnd = busy.conflict_windows[0].shoot_end_time.slice(0, 16).replace('T', ' ');
  await busyCard
    .locator('.b-window')
    .filter({ hasText: windowStart + ' 至 ' + windowEnd })
    .first()
    .waitFor();
  const declined = apiResult('/admin/orders/' + order + '/dispatch', 'POST');
  await busyCard.getByRole('button', { name: '确认指派' }).click();
  const rejection = await declined;
  assert.equal(rejection.status(), 409);
  assert.equal((await rejection.json()).code, 40001);
  await page.getByText(/40001/).first().waitFor();
  const accepted = apiResult('/admin/orders/' + order + '/dispatch', 'POST');
  await page
    .locator('[data-conflicted="false"]')
    .first()
    .getByRole('button', { name: '确认指派' })
    .click();
  assert.equal((await data(accepted)).order_status, 'DISPATCHED');
  await openRoute('/admin/analytics');
  for (const [label, magic] of [
    ['导出 PDF', '%PDF'],
    ['导出 Word', 'PK'],
  ]) {
    const save = page.waitForEvent('download');
    await page.getByRole('button', { name: label, exact: true }).click();
    const download = await save;
    const bytes = await readFile(await download.path());
    assert.equal(bytes.subarray(0, magic.length).toString(), magic);
  }
  await login('审计员');
  await openRoute('/security/audit');
  await page.getByLabel('目标表', { exact: true }).fill('photo_orders');
  const logs = page.waitForResponse(
    (r) =>
      pathFor(r) === '/api/v1/security/logs' &&
      new URL(r.url()).searchParams.get('target_table') === 'photo_orders',
  );
  await page.getByRole('button', { name: '筛选日志', exact: true }).click();
  const recent = (await data(logs)).items.find(
    (r) =>
      r.target_table === 'photo_orders' &&
      r.record_id === Number(order) &&
      r.action_type === 'UPDATE' &&
      r.new_data_json?.order_status === 'DISPATCHED',
  );
  assert.ok(recent);
  assert.equal(recent.old_data_json.order_status, 'APPROVED_WAIT_DISPATCH');
  assert.equal(recent.new_data_json.order_status, 'DISPATCHED');
  await checkLayout('audit');
  await page
    .locator('[data-log-id="' + recent.log_id + '"]')
    .getByRole('button', { name: '查看变更' })
    .click();
  const diff = page.getByRole('dialog');
  await diff.waitFor();
  assert.ok(
    (await diff.locator('.diff-del').allInnerTexts()).some((text) =>
      text.includes('APPROVED_WAIT_DISPATCH'),
    ),
  );
  assert.ok(
    (await diff.locator('.diff-add').allInnerTexts()).some((text) => text.includes('DISPATCHED')),
  );
  assert.deepEqual(errors, []);
  assert.deepEqual(imageFailures, []);
  console.log(
    'UI smoke 通过：首页、搜索、双图拉杆、作品、路线、对比、游客/摄影师工作台、运营、两国钻取及审计。',
  );
  console.log(
    '同单 #' +
      order +
      ' 冲突时段 ' +
      windowStart +
      ' 至 ' +
      windowEnd +
      '。409/40001 回滚后成功派单；PDF/DOCX 文件头正确；审计快照展示状态变更。',
  );
  console.log(
    '意外控制台错误/未捕获异常/图片 4xx、5xx：0。预期派单 409 浏览器诊断数：' + expectedHttp.length,
  );
} catch (e) {
  console.error('页面', page.url(), '控制台', errors, '失败图片', imageFailures);
  await page.screenshot({ path: path.join(process.env.SMOKE_OUTPUT, 'smoke-failure.png') });
  throw e;
} finally {
  await browser.close();
}
