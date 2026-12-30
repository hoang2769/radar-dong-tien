// Trang Công cụ: mọi công cụ ở một chỗ, bấm là nhảy tới đúng khung. [tên, tên thường gặp ở trang khác, trả lời câu gì, trang hoặc 'coin', mục của trang coin, tiêu đề khung cần tới, hình nhỏ, còn thiếu gì]
const CG=[
['Ví và cá voi',[
 ['Bóng gom hàng','Holder Flow Index','Nhóm Top 1–100, 101–200… nắm thêm hay bớt từng ngày','coin','own','Bong bóng trên đường giá','<path d="M3 17l5-6 5 3 8-8"/><circle cx="8" cy="11" r="2.500"/><circle cx="13" cy="14" r="3.500"/>'],
 ['Ví thay đổi nhiều nhất','Holder Momentum','Ví nào vừa thêm, vừa bớt, lên hay xuống hạng','coin','own','Ví thay đổi nhiều nhất','<path d="M11 6H4M11 12H7M11 18H9M13 6h3M13 12h8M13 18h5"/>'],
 ['Cụm ví cùng chiều','Clustering Wallets','Nhiều ví cùng thêm hoặc cùng bớt lượng giống nhau','holders','','Nhiều ví cùng thêm hoặc cùng bớt','<circle cx="6" cy="7" r="2.500"/><circle cx="17" cy="6" r="2.500"/><circle cx="12" cy="17" r="3"/><path d="M8 8.500l3 6M16 8l-3 6.500M8.500 7h6"/>'],
 ['Người nắm giữ','Elite Whale Radar','Ví lớn đang để tiền ở coin nào','holders','','','<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M12 12l6-6"/>']]],
['Mua bán trên sàn',[
 ['Dòng lệnh theo ngày','Daily Net Order Flow','Mỗi ngày bên mua hay bên bán mạnh hơn','coin','order','Dòng lệnh theo ngày','<path d="M3 12h18M6 12V6M10 12v5M14 12V4M18 12v4"/>'],
 ['Mua bán ở từng vùng giá','Net Buy/Sell Volume','Người ta mua mạnh ở giá nào, bán mạnh ở giá nào','coin','order','Mua trừ bán ở từng vùng giá','<path d="M12 3v18M12 6h7M12 10H6M12 14h4M12 18H4"/>'],
 ['Cá voi trên cột khối lượng','Whale Volume','Cột khối lượng nào có cá voi, họ mua hay bán','coin','order','Cột khối lượng nào có cá voi','<path d="M5 20v-6M10 20V9M15 20v-8M20 20V6"/><path d="M3 5c3-3 6-1 8 0-2 1-5 3-8 0z"/>']]],
['Giá',[
 ['Ai mua ở giá nào','Smart Positioning Radar','Người giữ đang lời hay lỗ, mốc nào là rẻ','coin','ta','Ai mua ở giá nào','<path d="M12 3v18" stroke-dasharray="2 3"/><circle cx="6" cy="7" r="2"/><circle cx="17" cy="12" r="2"/><circle cx="8" cy="17" r="2"/>'],
 ['Kỹ thuật','Technical Analysis','Xu hướng, đường trung bình, RSI','coin','ta','Kỹ thuật','<path d="M3 18l5-7 4 4 9-10"/><path d="M3 20c6-1 10-5 18-8"/>'],
 ['Mô phỏng gom hàng','Market Maker Accumulation','Nếu có người gom 1, 3, 6 tháng thì họ hòa vốn ở đâu','coin','ta','Mô phỏng gom hàng','<path d="M3 6l5 9h8l5-9"/><path d="M8 19h8"/>']]],
['Chọn coin',[
 ['Bảng bằng chứng','DSSI, MEFI','Bảy số liệu cạnh nhau, kết luận gom hay xả ở cuối','gom','','','<path d="M4 6h16M4 12h16M4 18h16M9 4v16M15 4v16"/>'],
 ['Điểm gom','Accumulation Strength','Xếp hạng coin từ 0 tới 100','score','','','<path d="M4 20V8h4v12M10 20V4h4v16M16 20v-8h4v8"/>'],
 ['Bảng chỉ số','Token Health Scan','Năm góc của một coin, so sánh tối đa 3 coin','coin','sum','Bảng chỉ số','<path d="M12 3l9 6.500-3.500 10.500h-11L3 9.500z"/><path d="M12 8l5 3.500-2 5.500H9l-2-5z"/>'],
 ['Bộ lọc coin','Coin Screener','Tự đặt điều kiện, web hiện coin khớp','tokens','','','<path d="M4 5h16l-6 7.500V19l-4-2v-4.500z"/>'],
 ['Lịch sử tín hiệu','Signal History','Web từng báo gì, và đúng bao nhiêu','check','','','<path d="M4 5h16v14H4zM8 10l2 2 4-4M8 16h8"/>'],
 ['Rủi ro','Risk Level','Coin nào dễ rơi mạnh, và vì sao','risk','','','<path d="M12 4l9 16H3z"/><path d="M12 10v5M12 17.500v.500"/>'],
 ['Coin nhỏ','GEM Radar','Tám điều kiện lọc coin vốn hóa nhỏ','gem','','','<path d="M7 4h10l4 6-9 11L3 10z M3 10h18"/>']]],
['Thị trường',[
 ['Ngành đang nóng','Narrative Heat Radar','Ngành nào nóng lên, token nào hút tiền','sector','','','<path d="M12 3c1 5 6 6 6 11a6 6 0 0 1-12 0c0-3 2-4 2-6 2 1 3 2 4-5z"/>'],
 ['Nhiệt thị trường','Fear & Greed','Thị trường nóng hay lạnh, vì sao','nhiet','','','<path d="M4 17a8 8 0 0 1 16 0"/><path d="M12 17l4-5"/>'],
 ['Cá voi Hyperliquid','Perp Trades Analysis','Tài khoản lớn mở và đóng long, short mỗi ngày','hl','','','<path d="M7 20V5M3 9l4-4 4 4M17 4v15M13 15l4 4 4-4"/>','']]]];
let cgAt=null,cgCo=mem('cgc','ethena');
const cgCoins=()=>D.tokens.filter(t=>t.id!='ethereum'&&gOf(t.id)?.c=='ethereum').sort((a,b)=>b.mc-a.mc),cgC=()=>{const L=cgCoins();return L.some(t=>t.id==cgCo)?cgCo:L[0]?.id||'bitcoin'},
 cgA=(x,cl,h)=>`<a class="${cl}" href="#${x[3]=='coin'?'token-'+cgC():x[3]}" data-cg="${esc(x[0])}">${h}</a>`;
function toolsP(){head('Công cụ','Bấm một công cụ để tới đúng chỗ');const L=cgCoins(),c=TK(cgC());
 app.innerHTML=`<section class="card cgpk"><label for="cgs">Xem cho coin</label>${c?logo(c,'s'):''}<select id="cgs">${L.map(t=>`<option value="${t.id}"${t.id==c?.id?' selected':''} data-notr>${esc(t.s)} · ${esc(t.name)}</option>`).join('')}</select><small class="mut">Áp dụng cho các công cụ có nhãn coin</small></section>
 ${CG.map(([g,T])=>`<section class="tg"><h2>${g}</h2><div class="cgg">${T.map(x=>cgA(x,'card cgc',`<span class="cgi">${ico(x[6])}</span><span><b>${x[0]}</b><i data-notr>${esc(x[1])}</i><small>${x[2]}</small>${x[7]?`<em class="sg">${x[7]}</em>`:''}</span>${x[3]=='coin'&&c?`<u data-notr>${esc(c.s)}</u>`:''}`)).join('')}</div></section>`).join('')}
 <details class="card"><summary>Tất cả các trang</summary>${NAV.slice(1).map(([g,L])=>`<h3>${g}</h3><div class="chips">${L.map(n=>`<a class="tag" href="#${n[0]}">${n[1]}</a>`).join('')}</div>`).join('')}</details>`;
 $('#cgs').onchange=e=>{cgCo=e.target.value;put('cgc',cgCo);keep(route);$('#cgs')?.focus()}}
/* Dải công cụ ở trang chủ */
const cgBar=()=>`<div class="sec"><h2>Công cụ</h2><a href="#tools">Xem tất cả →</a></div><div class="cgb">${CG.flatMap(g=>g[1]).filter(x=>['Bóng gom hàng','Ví thay đổi nhiều nhất','Cụm ví cùng chiều','Ai mua ở giá nào','Bảng bằng chứng','Dòng lệnh theo ngày','Rủi ro','Ngành đang nóng'].includes(x[0])).map(x=>cgA(x,'card cgm',`<span class="cgi">${ico(x[6])}</span><b>${x[0]}</b>`)).join('')}</div>`;
/* Nhảy tới khung: khung trên cùng tải dần làm trang dài ra, nên canh lại cho tới khi đứng yên hoặc người xem tự cuộn */
function cgSeek(vi){clearInterval(cgAt);const en=typeof tl1=='function'&&LANG=='en'?tl1(vi):vi,t0=Date.now();let done=0,y0=null,same=0;const stop=()=>{clearInterval(cgAt);['wheel','touchstart','keydown','pointerdown','hashchange'].forEach(k=>removeEventListener(k,stop))};
 setTimeout(()=>['wheel','touchstart','keydown','pointerdown','hashchange'].forEach(k=>addEventListener(k,stop,{passive:true})),400);
 cgAt=setInterval(()=>{const h=[...app.querySelectorAll('h2,h3')].find(e=>{const s=e.textContent.trim();return s.startsWith(vi)||s.startsWith(en)});if(Date.now()-t0>12e3)return stop();if(!h)return;
  const b=h.closest('.card')||h,top=$('header.top')?.getBoundingClientRect().height||0,y=Math.max(0,Math.round(b.getBoundingClientRect().top+scrollY-top-14));
  if(y===y0){if(++same>12)return stop()}else{same=0;y0=y;scrollTo(0,y)}
  if(!done){done=1;b.classList.add('cgf');setTimeout(()=>b.classList.remove('cgf'),2200)}},150)}
document.addEventListener('click',e=>{if(e.metaKey||e.ctrlKey||e.shiftKey)return;const a=e.target.closest?.('[data-cg]');if(!a)return;const x=CG.flatMap(g=>g[1]).find(x=>x[0]==a.dataset.cg);if(!x)return;if(x[4])P.tt=x[4];if(x[5])setTimeout(()=>cgSeek(x[5]),450)},true);
document.head.append(Object.assign(document.createElement('style'),{textContent:`
#app .cgpk{display:flex;flex-direction:row;flex-wrap:wrap;gap:10px 14px;align-items:center;justify-content:flex-start}#app .cgpk select{min-height:44px;width:auto;max-width:100%;flex:0 1 260px;min-width:0}.cgpk .lg{margin:0}
.cgg{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr))}.cgc{position:relative;display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:14px;align-items:start;padding:18px;color:inherit;text-decoration:none}
.cgi{display:grid;place-items:center;width:44px;height:44px;border-radius:14px;background:color-mix(in srgb,var(--acc) 14%,transparent);color:var(--acc)}.cgc b{display:block;font-weight:500;font-size:17px;line-height:1.3}.cgc i{display:block;font-style:normal;color:var(--mut);font-size:13px;margin:1px 0 6px}.cgc small{display:block;font-size:14px;line-height:1.45}.cgc em{font-style:normal;display:inline-block;margin-top:8px}.cgc u{text-decoration:none;font-size:12.5px;border-radius:12px;padding:3px 9px;background:var(--fill,var(--line));color:var(--mut)}
.cgc:hover,.cgm:hover{box-shadow:inset 0 0 0 2px var(--acc)}.cgb{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:10px}.cgm{display:grid;gap:10px;justify-items:center;align-content:start;text-align:center;padding:16px 8px;color:inherit;text-decoration:none}.cgm b{font-weight:400;font-size:14px;line-height:1.3}
.cgf{animation:cgf 2.1s ease}@keyframes cgf{0%,60%{box-shadow:0 0 0 3px var(--acc)}100%{box-shadow:0 0 0 3px transparent}}
@media(max-width:1000px){.cgb{grid-template-columns:repeat(4,minmax(0,1fr))}}@media(max-width:560px){.cgm{padding:14px 4px}.cgm b{font-size:12.5px}}@media(prefers-reduced-motion:reduce){.cgf{animation:none;outline:3px solid var(--acc)}}`}));
