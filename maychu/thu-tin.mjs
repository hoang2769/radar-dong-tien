// Thử đường /tin trên máy: báo giả, AI giả. Chạy: MF=<đường dẫn miniflare> node maychu/thu-tin.mjs
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
const { Miniflare } = await import(process.env.MF || 'miniflare');
const luc = Date.now(), rss = L => `<rss><channel>${L.map(([t, u, gio = 1, cat = '']) => `<item><title><![CDATA[${t}]]></title><link>${u}</link><pubDate>${new Date(luc - gio * 36e5).toUTCString()}</pubDate><category><![CDATA[${cat}]]></category></item>`).join('')}</channel></rss>`;
let hoi = {}, ai = [], kieu = 'ok', them = [];
const GIA = createServer((q, s) => { let b = ''; q.on('data', d => b += d); q.on('end', () => {
  if (q.url.startsWith('/bao/')) {
    const n = +q.url.slice(5); hoi[n] = (hoi[n] || 0) + 1;
    if (n == 0) { s.statusCode = 429; return s.end(); }
    if (n == 1) return s.end(rss([['Aave pays $63M &amp; more', 'https://a.b/1?utm=x'], ['Bitget loses 5% of users', 'https://a.b/2'], ['Old', 'https://a.b/cu', 24 * 20], ...Array.from({ length: 35 }, (_, i) => ['Aave pays $63M part ' + 'abcdefghijklmnopqrstuvwxyzABCDEFGHI'[i], 'https://a.b/n' + i, 2]), ['Ad', 'https://a.b/press-release/3'], ['Hack', 'javascript:alert(1)'], ...them]));
    if (n == 6) return s.end(rss([['Weak story', 'https://w.w/1']]));
    return s.end(n == 2 ? '<html>chặn</html>' : rss([]).replace('</channel>', '<item><title>x</title></item></channel>'));
  }
  const r = JSON.parse(b), L = JSON.parse(r.contents[0].parts[0].text), soat = L[0].vi != null; ai.push({ L, soat });
  if (kieu == 'het') { s.statusCode = 429; return s.end('{}'); }
  const out = soat ? L.map(x => ({ id: x.id, same: true, grounded: !x.title.includes('Bitget') })) : L.map(x => ({ id: x.id, vi: x.title.includes('Aave') ? 'Aave trả 63 triệu USD và hơn nữa' : x.title.includes('Bitget') ? 'Bitget mất 5% người dùng' : 'Tin có số bịa 99', why: 'Ai dùng nên để ý', en: 'Users may note' }));
  s.end(JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(out) }] } }] }));
}); }).listen(0); await new Promise(r => GIA.on('listening', r));
const G = `http://127.0.0.1:${GIA.address().port}`; let n = 0;
const ma = readFileSync(new URL('./worker.js', import.meta.url), 'utf8').replace('https://generativelanguage.googleapis.com', G).replace(/(\['[\w ]+', ')https:[^']+(', \d+\])/g, (_, a, b) => `${a}${G}/bao/${n++}${b}`);
const W = 'https://web.test', mf = new Miniflare({ modules: true, script: ma, compatibilityDate: '2026-01-01', durableObjects: { KHO: { className: 'Kho', useSQLite: true } }, bindings: { WEB: W, KHOA_AI: 'khoa-bi-mat', MAT_KHAU: 'mat-khau-dai-123' } });
let dat = 0, hong = 0; const ok = (t, d) => { d ? dat++ : hong++; if (!d) console.log('HỎNG', t); }, cho = t => new Promise(r => setTimeout(r, t));
const goi = async (d = '/tin', o = W, m = 'GET') => { const r = await mf.dispatchFetch('https://x.test' + d, { method: m, headers: o ? { origin: o } : {} }), t = await r.text(); return { s: r.status, t, j: t ? JSON.parse(t) : null }; };
ok('đủ 7 báo', n == 7); ok('web lạ bị chặn', (await goi('/tin', 'https://la.test')).s == 403 && (await goi('/tin', '')).s == 403); ok('bị chặn thì không đọc báo', !Object.keys(hoi).length);
const [r] = await Promise.all([goi(), goi(), goi()]); ok('đọc được', r.s == 200 && r.j.tin.length == 38 && r.j.dich == 1); ok('ba máy hỏi cùng lúc chỉ đọc báo một lần', Object.values(hoi).every(x => x == 1) && Object.keys(hoi).length == 7);
const T = u => r.j.tin.find(x => x.u == u); ok('bỏ quảng cáo, tin cũ, link lạ; gỡ mã', T('https://a.b/1').t == 'Aave pays $63M & more' && !T('https://a.b/press-release/3') && !T('https://a.b/cu'));
ok('báo lỗi được ghi lại', r.j.src.CoinDesk.ma == '429' && r.j.src.Decrypt.ma.includes('không phải') && r.j.src['The Block'].ok > 0 && !r.j.src.SEC.ma);
await cho(1500); let y = (await goi()).j, V = u => y.tin.find(x => x.u == u);
ok('đã dịch', V('https://a.b/1').vi == 'Aave trả 63 triệu USD và hơn nữa' && V('https://a.b/1').why); ok('câu vì sao không đạt thì bỏ', V('https://a.b/2').vi && V('https://a.b/2').why === ''); ok('báo để đối chiếu không dịch', !V('https://w.w/1').vi && !JSON.stringify(ai).includes('Weak'));
ok('dịch hết một lượt dù hơn 15 tin', y.tin.filter(x => x.src != 'Cointelegraph').every(x => x.vi)); ok('chưa tới giờ thì không đọc lại, không dịch lại', Object.values(hoi).every(x => x == 1) && ai.length == 6 && y.dich == 0); ok('chỉ lấy tin từ mốc', (await goi('/tin?tu=' + Math.floor(luc / 1000))).j.tin.length == 0); ok('không lộ khóa', !JSON.stringify(y).includes('bi-mat')); ok('chỉ đọc', (await goi('/tin', W, 'POST')).s != 200);
console.log(`${dat} đạt, ${hong} hỏng`); await mf.dispose(); GIA.close(); process.exit(hong ? 1 : 0);
