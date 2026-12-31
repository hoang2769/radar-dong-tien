// Thử máy chủ trên máy, AI giả. Chạy: npm i miniflare@4 (ở thư mục khác) rồi MF=<đường dẫn miniflare> node maychu/thu.mjs
import { readFileSync, readdirSync, mkdtempSync } from 'node:fs';
import { createServer } from 'node:http';
const { Miniflare } = await import(process.env.MF || 'miniflare');
let kieu = 'ok', nhan = [];
const AIGIA = createServer((q, s) => { let b = ''; q.on('data', d => b += d); q.on('end', () => {
  nhan.push({ url: q.url, khoa: q.headers['x-goog-api-key'], b: JSON.parse(b) });
  if (kieu == '429' || (kieu == 'dau' && q.url.includes('lite'))) { s.statusCode = 429; return s.end('{}'); }
  if (kieu == 'cham' && q.url.includes('lite')) return;
  if (kieu == 'hong') return s.end(JSON.stringify({ candidates: [{ content: { parts: [{ text: 'khong phai json' }] } }] }));
  s.end(JSON.stringify({ candidates: [{ content: { parts: [{ thought: true, text: 'nghĩ' }, { text: JSON.stringify({ ketluan: 'NEAR khỏe hơn', coin: ['NEAR', 'LINK', 'A', 'B'], chon: 'NEAR', ungho: ['a'], chonglai: ['b'], theodoi: 'c', huong: 'bay', hoitiep: [], nho: 'Thích mid cap' }) }] } }] }));
}); }).listen(0); await new Promise(r => AIGIA.on('listening', r));
const ma = readFileSync(new URL('./worker.js', import.meta.url), 'utf8').replace('https://generativelanguage.googleapis.com', `http://127.0.0.1:${AIGIA.address().port}`);
const CHO = mkdtempSync('/tmp/kba-');
const W = 'https://web.test', tao = v => new Miniflare({ modules: true, script: ma, compatibilityDate: '2026-01-01', durableObjects: { KHO: { className: 'Kho', useSQLite: true } }, durableObjectsPersist: CHO, bindings: { WEB: W, ...v } });
const mf = tao({ KHOA_AI: 'khoa-bi-mat', MAT_KHAU: 'mat-khau-dai-123', MOI_NGAY: '8' }); let dat = 0, hong = 0;
const ok = (t, d) => { d ? dat++ : hong++; if (!d) console.log('HỎNG', t); };
const goi = async (d, { m = 'POST', b, p, o = W, ip = '1.1.1.1', f = mf } = {}) => { const r = await f.dispatchFetch('https://x.test' + d, { method: m, body: m == 'POST' ? (typeof b == 'string' ? b : JSON.stringify(b ?? {})) : undefined, headers: { ...o && { origin: o }, 'cf-connecting-ip': ip, ...p && { authorization: 'Bearer ' + p } } }); const t = await r.text(); return { s: r.status, h: r.headers, t, j: t ? JSON.parse(t) : null }; };
let r = await goi('/', { m: 'GET', o: '' }); ok('trang kiểm', r.j.sansang && !r.t.includes('bi-mat'));
const thieu = tao({ MAT_KHAU: 'ngan' }); r = await goi('/', { m: 'GET', f: thieu }); ok('báo thiếu', !r.j.sansang && r.j.thieu.length == 2); ok('thiếu thì không cho vào', (await goi('/vao', { b: { matkhau: 'ngan' }, f: thieu })).s == 503); await thieu.dispose();
ok('web lạ bị chặn', (await goi('/vao', { b: { matkhau: 'mat-khau-dai-123' }, o: 'https://la.test' })).s == 403); ok('không nguồn bị chặn', (await goi('/so', { m: 'GET', o: '' })).s == 403);
ok('hỏi trước được phép', (await goi('/hoi', { m: 'OPTIONS' })).h.get('access-control-allow-origin') == W); ok('hỏi trước từ web lạ', (await goi('/hoi', { m: 'OPTIONS', o: 'https://la.test' })).s == 403);
for (const [m, d] of [['GET', '/so'], ['POST', '/hoi'], ['POST', '/nho'], ['POST', '/nho/xoa'], ['POST', '/chat/xoa'], ['POST', '/nhatky'], ['GET', '/dongbo'], ['POST', '/dongbo'], ['POST', '/dongbo/xoa'], ['POST', '/ra']]) { ok('chưa vào ' + d, (await goi(d, { m })).s == 401); ok('phiên giả ' + d, (await goi(d, { m, p: 'a'.repeat(64) })).s == 401); }
ok('không gọi AI khi chưa vào', !nhan.length);
for (let i = 0; i < 8; i++) ok('sai mật khẩu', (await goi('/vao', { b: { matkhau: 'x' + i }, ip: '9.9.9.9' })).s == 401);
ok('khóa sau 8 lần sai', (await goi('/vao', { b: { matkhau: 'mat-khau-dai-123' }, ip: '9.9.9.9' })).s == 429);
r = await goi('/vao', { b: { matkhau: 'mat-khau-dai-123' } }); const p = r.j.phien; ok('vào được từ máy khác', /^[0-9a-f]{64}$/.test(p)); const p2 = (await goi('/vao', { b: { matkhau: 'mat-khau-dai-123' }, ip: '2.2.2.2' })).j.phien;
r = await goi('/hoi', { p, b: { cau: 'So sánh', so: { a: 1.5 } } }); ok('hỏi được', r.s == 200 && r.j.dap.ketluan == 'NEAR khỏe hơn' && r.j.dap.coin.length == 3 && r.j.dap.huong == 'chuaro'); ok('khóa chỉ tới AI', nhan[0].khoa == 'khoa-bi-mat' && !r.t.includes('bi-mat')); ok('hỏi bản nhanh trước, một lượt', nhan.length == 1 && nhan[0].url.includes('lite')); ok('gửi kèm số', JSON.stringify(nhan[0].b).includes('1.5'));
ok('nhớ', (await goi('/nho', { p, b: { chu: 'Thích mid cap' } })).j.id == 1); r = await goi('/hoi', { p: p2, b: { cau: 'Tiếp' } }); ok('máy hai dùng chung trí nhớ', JSON.stringify(nhan.at(-1).b).includes('- Thích mid cap') && r.j.dap.nho == ''); ok('nhớ câu trước', nhan.at(-1).b.contents.length == 3);
kieu = 'dau'; const t1 = Date.now(); ok('bản nhanh lỗi thì gọi bản kỹ ngay', (await goi('/hoi', { p, b: { cau: 'x' } })).s == 200 && Date.now() - t1 < 3000); kieu = '429'; r = await goi('/hoi', { p, b: { cau: 'x' } }); ok('hết lượt', r.s == 502 && r.j.loi.includes('hết lượt')); kieu = 'hong'; ok('AI trả lời hỏng', (await goi('/hoi', { p, b: { cau: 'x' } })).s == 502); kieu = 'ok';
kieu = 'cham'; const t0 = Date.now(); r = await goi('/hoi', { p, b: { cau: 'x' } }); ok('bản nhanh chậm thì bản kỹ trả lời', r.s == 200 && Date.now() - t0 < 13000); kieu = 'ok';
ok('câu trống', (await goi('/hoi', { p, b: { cau: ' ' } })).s == 400); ok('nội dung hỏng', (await goi('/hoi', { p, b: '{' })).s == 400); ok('quá dài', (await goi('/hoi', { p, b: { cau: 'x', so: 'y'.repeat(70000) } })).s == 413);
const nk = { coin: 'near', ma: 'NEAR', huong: 'tot', gia: 2.65, luc: 1 }; ok('ghi nhật ký', (await goi('/nhatky', { p, b: nk })).j.ok == 1); ok('mỗi ngày một dòng', (await goi('/nhatky', { p, b: nk })).j.ok == 0); ok('nhật ký thiếu giá', (await goi('/nhatky', { p, b: { ...nk, coin: 'b', gia: 'x' } })).s == 400);
r = await goi('/so', { m: 'GET', p: p2 }); ok('đồng bộ', r.j.nho.length == 1 && r.j.chat.length == 4 && r.j.nhatky.length == 1 && Date.now() - r.j.nhatky[0].luc < 6e4);
await goi('/nho/xoa', { p, b: { id: 1 } }); await goi('/chat/xoa', { p }); r = await goi('/so', { m: 'GET', p }); ok('xóa được', !r.j.nho.length && !r.j.chat.length && r.j.nhatky.length == 1);
const A = 'a'.repeat(32), B = 'b'.repeat(32), gd = (ma, ban, d, moi) => goi('/dongbo', { p, b: { ma, ban, goi: { iv: 'i', d }, ...moi && { moi } } }).then(x => x.j), ld = (ma, ban) => goi(`/dongbo?ma=${ma}&ban=${ban}`, { m: 'GET', p: p2 }).then(x => x.j);
ok('đồng bộ: chưa có', (await ld(A, 0)).ban === 0); ok('đồng bộ: bản đã xóa không tự sống lại', (await gd(A, 3, 'x')).mat == 1); ok('đồng bộ: gửi lần đầu', (await gd(A, 0, 'goi-1')).ban == 1);
let y = await ld(A, 0); ok('đồng bộ: máy hai nhận', y.ban == 1 && y.goi.d == 'goi-1'); y = await ld(A, 1); ok('đồng bộ: không đổi thì không gửi lại', y.ban == 1 && !y.goi);
const hai = await Promise.all([gd(A, 1, 'x1'), gd(A, 1, 'x2')]); ok('đồng bộ: gửi cùng lúc chỉ một máy ghi được', hai.filter(x => x.ban == 2 && !x.xung).length == 1 && hai.filter(x => x.xung).length == 1); ok('đồng bộ: cầm bản cũ thì không đè được', (await gd(A, 1, 'x3')).xung == 1 && (await gd(A, 0, 'x3')).xung == 1 && (await ld(A, 0)).goi.d != 'x3');
ok('đồng bộ: mã khác không đọc không ghi', (await ld(B, 0)).khac == 1 && !(await ld(B, 0)).goi && (await gd(B, 0, 'z')).khac == 1); await goi('/dongbo/xoa', { p, b: { ma: B } }); ok('đồng bộ: mã khác không xóa được', (await ld(A, 0)).ban == 2);
ok('đồng bộ: bật lại từ đầu', (await gd(B, 0, 'moi', 1)).ban == 1 && (await ld(A, 2)).khac == 1); await goi('/dongbo/xoa', { p, b: { ma: B } }); ok('đồng bộ: xóa', (await ld(B, 1)).ban === 0);
ok('đồng bộ: gói sai', (await goi('/dongbo', { p, b: { ma: 'x', ban: 0, goi: {} } })).s == 400 && (await goi('/dongbo', { p, b: { ma: A, ban: 0, goi: { iv: 'i', d: 'd'.repeat(6e5) } } })).s == 413);
ok('đường lạ', (await goi('/abc', { p })).s == 404); await goi('/ra', { p }); ok('thoát', (await goi('/so', { m: 'GET', p })).s == 401 && (await goi('/so', { m: 'GET', p: p2 })).s == 200);
const luu = readdirSync(CHO, { recursive: true, withFileTypes: true }).filter(f => f.isFile()).map(f => readFileSync(f.parentPath + '/' + f.name, 'latin1')).join('');
ok('không lưu mã phiên gốc, mật khẩu, khóa', luu.includes('nhatky') && ![p2, 'mat-khau-dai-123', 'khoa-bi-mat'].some(x => luu.includes(x)));
let tran; for (let i = 0; i < 9; i++) tran = await goi('/hoi', { p: p2, b: { cau: 'x' } }); ok('trần mỗi ngày', tran.s == 429 && tran.j.loi.includes('8 câu'));
console.log(`${dat} đạt, ${hong} hỏng`); await mf.dispose(); AIGIA.close(); process.exit(hong ? 1 : 0);
