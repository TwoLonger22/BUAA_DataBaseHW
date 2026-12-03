import assert from 'node:assert/strict';

export async function exerciseExplore(page, url, scene) {
  const pending = (path) =>
    page.waitForResponse(
      (response) =>
        response.request().method() === 'POST' &&
        new URL(response.url()).pathname === '/api/v1' + path,
    );
  async function submit(path, button) {
    const [response] = await Promise.all([pending(path), button.click()]);
    assert.ok(response.ok(), response.url() + ' ' + response.status());
    return (await response.json()).data;
  }

  await page.getByRole('button', { name: '投稿新地标' }).click();
  const form = page.getByRole('dialog');
  await form.getByLabel('地标名称').fill('巡礼机位联调试拍点');
  await form
    .getByRole('combobox', { name: '国家 / 地区' })
    .selectOption({ label: '中华人民共和国' });
  await form.getByRole('combobox', { name: '省 / 都道府县' }).selectOption({ index: 1 });
  await form.getByRole('combobox', { name: '城市', exact: true }).selectOption({ index: 1 });
  await form.getByLabel('对应作品').selectOption(String(scene.work_id));
  await form.getByLabel('机位指南').fill('从公共步行道对照原作取景。');
  const spot = await submit('/spots/submit', form.getByRole('button', { name: '提交审核' }));
  assert.equal(spot.audit_status, 'PENDING');
  await form.waitFor({ state: 'hidden' });

  const spotResult = page.waitForResponse(
    (r) => new URL(r.url()).pathname === '/api/v1/spots/' + scene.spot_id,
  );
  await page.goto(url + '/spots/' + scene.spot_id + '?scene=' + scene.ws_id);
  const existing = (await (await spotResult).json()).data;
  assert.ok(existing.checkins.length > 0);
  const checkin = existing.checkins[0];
  const liked = await submit(
    '/checkins/' + checkin.checkin_id + '/like',
    page.getByRole('button', { name: '点赞' }).first(),
  );
  assert.equal(liked.like_count, checkin.like_count + 1);

  await page.getByRole('button', { name: '上传实拍打卡' }).click();
  const photo = await page.request.get(url + scene.cover_img_url);
  assert.ok(photo.ok());
  await form.getByLabel('实拍照片').setInputFiles({
    name: '巡礼实拍.jpg',
    mimeType: 'image/jpeg',
    buffer: await photo.body(),
  });
  await form.getByLabel('打卡手记').fill('沿台阶取景的同机位实拍。');
  const uploaded = await submit('/checkins', form.getByRole('button', { name: '提交打卡' }));
  assert.equal(uploaded.audit_status, 'PENDING');
  await form.waitFor({ state: 'hidden' });

  await page.getByRole('button', { name: '预约旅拍' }).click();
  await form.getByLabel('开始时间（北京时间）').fill('2099-05-01T10:00');
  await form.getByLabel('结束时间（北京时间）').fill('2099-05-01T11:00');
  await form.getByLabel('旅拍预算（元）').fill('620');
  await form.getByLabel('拍摄要求').fill('希望保留台阶与车站的画面构图。');
  const order = await submit('/orders', form.getByRole('button', { name: '提交旅拍预约' }));
  assert.equal(order.order_status, 'PENDING_AUDIT');
  assert.equal(order.spot_id, scene.spot_id);
  await page.waitForURL('**/workspace?tab=orders');
  console.log('游客真实操作：新地标及实拍进入待审、打卡点赞 +1、预约成功跳转我的订单。');
}
