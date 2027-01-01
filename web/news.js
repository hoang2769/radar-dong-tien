// Trang Tin tức. Dữ liệu: data/news.json (news.py), nạp sẵn vào EXTRA.news.
document.head.insertAdjacentHTML('beforeend',`<style>
.nwz{display:grid;grid-template-columns:44px minmax(0,1fr) auto;gap:4px 14px;align-items:center;padding:14px 0;border-top:1px solid var(--line)}.nwz:first-child{border-top:0}
.nwz .lg,.nwz .ni{width:40px;height:40px}.ni{display:grid;place-items:center;border-radius:50%;background:var(--hi);color:var(--mut)}.ni svg{width:20px;height:20px}
.nwz a.nt{color:inherit;text-decoration:none;font-size:16.5px;line-height:1.35;overflow-wrap:anywhere}.nwz a.nt:hover,.nbig a.nt:hover{text-decoration:underline;text-underline-offset:4px}
.nm1{display:flex;flex-wrap:wrap;gap:2px 10px;margin-top:4px;font-size:13.5px;color:var(--mut)}.nm1 a{color:inherit}.nm1 .k0{color:var(--ink)}
.nre{text-align:right;white-space:nowrap;line-height:1.3}.nre b{font-size:17px}.nre small{display:block;color:var(--mut)}
.nbig{position:relative;overflow:hidden;display:flex;flex-direction:column;gap:14px}.nbig a.nt{color:inherit;text-decoration:none;font-size:36px;line-height:1.18;letter-spacing:-.03em;font-weight:500;overflow-wrap:anywhere}.nbig .nwy{font-size:17px;line-height:1.45;margin:0}.nbig .nbt{margin-top:auto;display:flex;flex-wrap:wrap;gap:14px 26px;align-items:end}.nbig .nbt .nre{text-align:left}.nbig .nbt .nre b{font-size:26px}.nbig .ctl{gap:8px 12px}.nbig>*{position:relative}.nbig>svg.nbk{position:absolute;right:-24px;bottom:-34px;width:270px;height:270px;fill:none;stroke:currentColor;stroke-width:1.1;opacity:.13}
.nxs{display:flex;flex-wrap:wrap;gap:6px;font-size:13.5px}.nxs span{background:var(--hi);border-radius:14px;padding:3px 11px}
.nsm .nwz{grid-template-columns:36px minmax(0,1fr);padding:11px 0}.nsm .nwz .lg,.nsm .nwz .ni{width:34px;height:34px}.nsm a.nt{font-size:15.5px}.nsm .nre{grid-column:2;text-align:left;display:flex;gap:7px;align-items:baseline;font-size:13.5px}.nsm .nre b{font-size:14.5px}.nsm .nre small{display:inline;font-size:13.5px}
.nfl{overflow-x:auto;scrollbar-width:none;margin:0 -6px}.nfl .seg{display:inline-flex;flex-wrap:nowrap;max-width:none;overflow:visible}.nfl button{white-space:nowrap}.nsd{display:grid;gap:16px;align-content:start}.nsub{margin:18px 0 0;font-size:14px;color:var(--mut)}
@media(max-width:700px){.nbig>svg.nbk{width:130px;height:130px;right:-14px;bottom:-20px}.nbig a.nt{font-size:24px}.nst .nwz{grid-template-columns:40px minmax(0,1fr)}.nst .nre{grid-column:2;text-align:left;display:flex;gap:7px;align-items:baseline}.nst .nre b{font-size:15px}.nst .nre small{display:inline;font-size:13.5px}.nst .nwz .lg,.nst .nwz .ni{width:36px;height:36px}}
.nmo{color:var(--bg);background:var(--ink);border-radius:9px;padding:0 8px;font-size:12px;line-height:18px;font-weight:500}.tld{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--up);margin-right:7px;animation:tld 2s ease-in-out infinite}@keyframes tld{50%{opacity:.35}}
#tlb{position:fixed;z-index:40;left:50%;top:calc(78px + env(safe-area-inset-top));transform:translateX(-50%);min-height:44px;padding:0 20px;border-radius:22px;border:0;background:var(--ink);color:var(--bg);font:inherit;font-size:15px;box-shadow:0 8px 24px #0005;cursor:pointer}@media(prefers-reduced-motion:reduce){.tld{animation:none}}
</style>`);
const NKN={hack:'Bị hack, sự cố',pl:'Pháp lý',etf:'ETF, tổ chức',ny:'Niêm yết',mk:'Mở khóa, token',vm:'Vĩ mô',da:'Dự án',kh:'Khác'},
 NIC={hack:'M12 3 4 6v6c0 4.500 3.200 7.500 8 9 4.800-1.500 8-4.500 8-9V6zM12 8v5M12 16v.01',pl:'M12 4v16M7 20h10M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z',etf:'M4 20h16M5 10h14L12 4zM7 10v7M12 10v7M17 10v7',ny:'M4 12h16M12 4v16',mk:'M6 11h12v9H6zM9 11V7a3 3 0 0 1 6 0',vm:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',da:'M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8',kh:'M5 5h14v14H5zM8 9h8M8 13h5'},
 nEn=()=>typeof LANG!='undefined'&&LANG=='en',nAll=()=>{const N=typeof EXTRA!='undefined'&&EXTRA.news;if(!N?.items)return[];if(TL.rx&&N._v!=TL.v)tlGop(N);return N.items},nU=u=>/^https:\/\//.test(u||'')?esc(u):'#tin',nA=u=>`href="${nU(u)}" target="_blank" rel="noopener"`,
 nTit=x=>nEn()?x.o:x.vi||x.o,nTx=x=>nEn()||!x.vi?`<span data-notr lang="en">${esc(nTit(x))}</span>`:esc(x.vi),
 nIco=x=>{const t=(x.c||[]).map(TK).find(Boolean);return t?`<a href="#token-${t.id}" aria-label="${esc(t.s)}">${logo(t)}</a>`:`<span class="ni"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${NIC[x.on===0?'kh':x.k]||NIC.kh}"/></svg></span>`},
 nSrc=x=>new Set([x.src,...(x.more||[]).map(m=>m[0])]),
 // Phản ứng giá: chỉ hiện khi có đúng giá phút tin ra và giá lúc cập nhật
 nRe=(x,id)=>{const i=id&&x.r?.[id]?id:(x.c||[]).find(c=>x.r?.[c]),r=x.r?.[i],t=TK(i);return r&&t?`<span class="nre" data-t="${esc(`${t.s} lúc có tin: ${price(r[0])}\nGiá lúc cập nhật: ${price(r[1])}${i!='bitcoin'&&x.b!=null?`\nBitcoin cùng lúc: ${pc(x.b)}`:''}`)}"><b class="num">${cp(Math.abs(r[2])<.05?0:r[2])}</b><small>${esc(t.s)} từ lúc có tin</small></span>`:''},
 nMeta=(x,big)=>{const n=nSrc(x).size,m0=TL.moi.has(x.u)?`<b class="nmo">${nEn()?'New':'Mới'}</b>`:'',o=(x.more||[]).filter((m,i,a)=>m[0]!=x.src&&a.findIndex(y=>y[0]==m[0])==i);return`<span class="nm1">${m0}${big?'':`<span class="k0">${x.on===0?'Hủy niêm yết':NKN[x.k]||NKN.kh}</span>`}<span>${esc(x.src)}</span>${o.map(m=>`<a ${nA(m[1])}>${esc(m[0])}</a>`).join('')}<span>${ago(x.ts*1e3)}</span>${n>1&&!big?`<b class="k0">${n} báo cùng đưa</b>`:''}${!nEn()&&!x.vi?'<span>nguyên văn tiếng Anh</span>':''}</span>`},
 nRow=(x,id)=>`<div class="nwz">${nIco(x)}<div><a class="nt" ${nA(x.u)}>${nTx(x)}</a>${nMeta(x)}</div>${nRe(x,id)}</div>`,
 nWhy=x=>{const w=nEn()?x.wen:x.why;return w?`<p class="nwy"${nEn()?' data-notr':''}>${esc(w)}</p>`:''};
/* Tin liên tục: máy chủ riêng đọc báo vài phút một lần. Ở đây lọc và gộp đúng bộ luật của news.py (data/tin_luat.json) rồi thêm vào danh sách sẵn có */
const TL={v:0,L:[],at:0,moi:new Set,dau:0};
function tlLuat(j){const r=p=>new RegExp(p,'i');TL.j={...j,rules:j.rules.map(([k,p])=>[k,r(p)]),junk:r(j.junk),round:r(j.round),crypto:r(j.crypto),fomc:r(j.fomc),stop:new Set(j.stop)};TL.rx=new RegExp(j.rx,'g')}
const tlCoin=t=>{const c=t.match(/\p{L}/gu)||[];if(c.length&&c.filter(x=>x!=x.toLowerCase()).length/c.length>.7)return[];const o=[];for(const m of t.matchAll(TL.rx))for(const k in m.groups)if(m.groups[k]!=null){const i=TL.j.own[k];if(i&&!o.includes(i))o.push(i);break}return o},
 tlLoai=(t,c)=>TL.j.rules.find(([,r])=>r.test(t))?.[0]||(c?.includes('Law and Order')?'pl':'kh'),
 tlGiu=(t,s,c)=>s=='Fed'?TL.j.fomc.test(t):!TL.j.junk.test(t)&&(c.length>0||TL.j.crypto.test(t)||(s=='The Block'||s=='CoinDesk')&&['hack','mk'].includes(tlLoai(t))),
 tlGoc=t=>{const o=new Set;for(let w of t.toLowerCase().replace(/,/g,'').replace(/['’](?:s(?![\p{L}\p{N}_])|(?=[\p{L}\p{N}_]))/gu,'').match(/[a-z0-9$.%]+/g)||[]){w=w.replace(/^[.$]+|[.$]+$/g,'');if(w.length>1&&!TL.j.stop.has(w)&&!/^20\d\d$/.test(w))o.add(w.length>4?w.replace(/(?:ing|ies|ed|es|s)$/,''):w)}return o},
 tlTrung=(a,b)=>{const A=tlGoc(a),B=tlGoc(b),C=[...A].filter(x=>B.has(x));return C.length>=3&&C.length/Math.max(1,Math.min(A.size,B.size))>=.5&&C.filter(x=>!['bitcoin','btc','ethereum','eth','ether','etf','million','billion','price'].includes(x)).length>=2},
 tlDiem=x=>{const B=TL.j.base,w=[[NKN[x.k],B[x.k]]],n=nSrc(x).size,m=Math.max(0,...(x.c||[]).map(i=>TK(i)?.mc||0)),U={k:1e3,thousand:1e3,m:1e6,mn:1e6,million:1e6,b:1e9,bn:1e9,billion:1e9,t:1e12,tn:1e12,trillion:1e12},
  a=Math.max(0,...[...x.o.matchAll(/\$\s?(\d[\d,]*(?:\.\d+)?)\s?(?:(k|thousand|m|mn|million|b|bn|billion|t|tn|trillion)(?!\w))?/gi)].map(q=>+q[1].replace(/,/g,'')*(U[(q[2]||'').toLowerCase()]||1)));
  if(n>1)w.push([`${n} báo cùng đưa`,Math.min(50,25*(n-1))]);if(m>=1e11)w.push(['Nhắc coin rất lớn',15]);else if(m>=1e9)w.push(['Nhắc coin trên $1 tỷ',10]);else if(m)w.push(['Nhắc coin trong danh sách',5]);
  if(a>=1e9)w.push(['Số tiền từ $1 tỷ',15]);else if(a>=5e7)w.push(['Số tiền từ $50 triệu',10]);if(TL.j.goc.includes(x.src))w.push(['Văn bản gốc của cơ quan Mỹ',15]);if(x.ru)w.push(['Bài tổng hợp hoặc bình luận',-30]);
  x.w=w;x.s=Math.max(0,w.reduce((s,q)=>s+q[1],0))};
function tlGop(N){N._v=TL.v;const I=N.items,co=new Map;for(const x of I){co.set(x.u,x);for(const m of x.more||[])co.set(m[1],null)}
 const yeu=new Set(TL.j.weak),L=[...TL.L].sort((a,b)=>yeu.has(a.src)-yeu.has(b.src)||a.ts-b.ts);
 for(const r of L){if(!/^https:\/\//.test(r.u||''))continue;if(co.has(r.u)){const x=co.get(r.u);if(x&&!x.vi&&r.vi&&r.t==x.o){x.vi=r.vi}continue}
  const c=tlCoin(r.t);if(!tlGiu(r.t,r.src,c))continue;const ru=TL.j.round.test(r.t)||/Opinion|Long Reads/.test(r.cat||'');
  const y=!ru&&I.find(y=>y.on==null&&!y.ru&&Math.abs(y.ts-r.ts)<=172800&&tlTrung(y.o,r.t));
  if(y){(y.more??=[]).push([r.src,r.u,r.ts]);co.set(r.u,null);tlDiem(y);continue}
  if(yeu.has(r.src))continue;
  const x={ts:r.ts,o:r.t,u:r.u,src:r.src,k:r.src=='SEC'?'pl':r.src=='Fed'?'vm':tlLoai(r.t,r.cat),c,...(r.vi&&{vi:r.vi}),...(ru&&{ru:1})};tlDiem(x);I.push(x);co.set(r.u,x);
  if(TL.dau&&!ru)TL.moi.add(r.u)}
 I.sort((a,b)=>b.ts-a.ts)}
/* Bấm "Có tin mới" hoặc đang ở đầu trang thì vẽ lại; đang đọc dở phía dưới thì chỉ báo, không làm trang nhảy */
function tlBao(n){let b=$('#tlb');if(!n){b?.remove();return}if(!b){document.body.insertAdjacentHTML('beforeend','<button id="tlb"></button>');b=$('#tlb');b.onclick=()=>{b.remove();keep(route);scrollTo({top:0,behavior:'smooth'})}}b.textContent=nEn()?`${n} new ${n>1?'stories':'story'}`:`Có ${n} tin mới`}
let tlHen=0;
async function tlDoc(lai=0){clearTimeout(tlHen);if(document.hidden)return;let cho=150;try{if(typeof KBU=='undefined'||!KBU||!EXTRA.news?.items)throw 0;
  if(!TL.j){const r=await fetch('data/tin_luat.json',{cache:'no-cache'});if(!r.ok)throw 0;tlLuat(await r.json())}
  const r=await fetch(`${KBU}/tin?tu=${Math.floor(Date.now()/1e3)-172800}`,{signal:AbortSignal.timeout(20000)});if(!r.ok)throw 0;const d=await r.json();if(!Array.isArray(d.tin))throw 0;
  const truoc=TL.moi.size,chu=new Map(nAll().map(x=>[x.u,(x.vi||'')+nSrc(x).size]));TL.L=d.tin;TL.at=d.luc;TL.v++;const A=nAll();TL.dau=1;
  if(d.dich&&lai<10)cho=12;const doi=A.filter(x=>chu.get(x.u)!=(x.vi||'')+nSrc(x).size).length,moi=TL.moi.size-truoc;
  if(location.hash=='#tin'){if(scrollY<240){if(doi||!$('.tlc'))keep(route);tlBao(0)}else if(moi){TL.cho=(TL.cho||0)+moi;tlBao(TL.cho)}const e=$('.tlc');if(e)e.textContent=tlGio()}
 }catch{cho=300}tlHen=setTimeout(()=>tlDoc(cho==12?lai+1:0),cho*1e3)}
const tlGio=()=>nEn()?`Live, checked ${ago(TL.at)}`:`Tự cập nhật, kiểm ${ago(TL.at)}`;
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&Date.now()-TL.at>9e4)tlDoc()});addEventListener('hashchange',()=>{TL.cho=0;tlBao(0);if(location.hash=='#tin'&&Date.now()-TL.at>9e4)tlDoc()});setTimeout(()=>tlDoc(),4000);
const nTop=(h,n)=>{const c=Date.now()-h*36e5;return nAll().filter(x=>!x.ru&&x.ts*1e3>c).sort((a,b)=>b.s-a.s||b.ts-a.ts).slice(0,n)};
/* n tin quan trọng nhất trong 48 giờ */
function tinHot(n=5){return nTop(48,n).map(x=>({...x,t:nTit(x),at:x.ts*1e3}))}
/* Tin của một coin; id lấy phản ứng giá của đúng coin đó */
function tinCoin(id,n=6){const L=nAll().filter(x=>(x.c||[]).includes(id)&&!x.ru).slice(0,n);return L.length?`<div class="nsm">${L.map(x=>nRow(x,id)).join('')}</div>`:''}
const nBig=(x,w)=>`<section class="card ma nbig" style="--w:${w}"><svg class="nbk" viewBox="0 0 24 24" aria-hidden="true"><path d="${NIC[x.k]||NIC.kh}"/></svg><div class="ctl">${nIco(x)}<span>${x.on===0?'Hủy niêm yết':NKN[x.k]||NKN.kh}</span></div><a class="nt" ${nA(x.u)}>${nTx(x)}</a>${nWhy(x)}<div class="nxs">${(x.w||[]).filter(w=>w[1]>0).slice(1).map(w=>`<span>${esc(w[0])}</span>`).join('')}</div><div class="nbt">${nRe(x)}${nMeta(x,1)}</div></section>`;
function tinHome(L){if(!L?.length)return'';return`<div class="bn">${nBig(L[0],L.length>1?7:12)}${L.length>1?`<section class="card nsm" style="--w:5">${L.slice(1,5).map(x=>nRow(x)).join('')}</section>`:''}</div>`}
function nVotes(){const now=Date.now()/1e3,L=Object.entries(VW.vote||{}).flatMap(([i,a])=>a.map(v=>({t:TK(i),e:v[0],n:v[1],u:v[2],on:v[3]=='active'&&v[0]>now}))).filter(v=>v.t),A=L.filter(v=>v.on).sort((a,b)=>a.e-b.e),C=L.filter(v=>!v.on&&v.e<=now).sort((a,b)=>b.e-a.e),S=[...A,...C].slice(0,4);
 return`<section class="card nsm"><h2>Bỏ phiếu dự án</h2>${A.length?'':'<p class="mut">Không có cuộc nào đang mở. Dưới đây là các cuộc vừa đóng.</p>'}${S.map(v=>`<div class="nwz"><a href="#token-${v.t.id}" aria-label="${esc(v.t.s)}">${logo(v.t)}</a><div><a class="nt" ${nA(v.u)}><span data-notr lang="en">${esc(v.n)}</span></a><span class="nm1"><span class="k0">${esc(v.t.s)}</span><span>${v.on?`còn mở tới ${day(v.e*1e3)}`:`đã đóng ${day(v.e*1e3)}`}</span></span></div></div>`).join('')||''}</section>`}
function nExch(){const X=EXTRA.news,L=nAll().filter(x=>x.on!=null),g=(on,h,no)=>{const l=L.filter(x=>x.on==on).slice(0,5);return`<p class="nsub">${h}</p>${l.map(x=>nRow(x)).join('')||`<p class="mut">${no}</p>`}`};
 return`<section class="card nsm"><h2>Sàn mở và hủy giao dịch</h2>${g(0,'Hủy niêm yết','30 ngày qua chưa thấy.')}${g(1,'Mở giao dịch','30 ngày qua chưa thấy.')}<p class="nsub">Đang đọc: ${['OKX','Bitget','Bybit','Binance'].filter(s=>X.src?.[s]&&X.at/1e3-X.src[s]<7200).join(', ')||'chưa sàn nào'}</p></section>`}
function tinP(){const X=EXTRA.news,tc=TL.at&&Date.now()-TL.at<9e5;TL.cho=0;tlBao(0);head('Tin tức',!tc&&X?.at?`Tin crypto đã lọc, cập nhật ${ago(X.at)}`:'Tin crypto đã lọc');if(!nAll().length){app.innerHTML=none1('tin tức');return}
 P.tn??='';P.tm??=16;const A=nAll(),H48=nTop(48,5),H=H48.length>1?H48:nTop(168,5),K=Object.keys(NKN).filter(k=>A.some(x=>x.k==k&&!x.ru)),
  L=A.filter(x=>P.tn=='ru'?x.ru:!x.ru&&(P.tn==''||(P.tn=='w'?(x.c||[]).some(i=>watch.has(i)):x.k==P.tn))),
  no=P.tn=='w'?(watch.size?'14 ngày qua chưa có tin nào nhắc tên coin bạn theo dõi.':'Bạn chưa theo dõi coin nào. Bấm ngôi sao ở trang coin để thêm.'):'Chưa có tin loại này.';
 app.innerHTML=`<div class="bn">${H.length?nBig(H[0],6)+`<section class="card nsm" style="--w:6"><h2>${H48.length>1?'Đáng chú ý trong 48 giờ':'Đáng chú ý trong 7 ngày'}</h2>${H.slice(1).map(x=>nRow(x)).join('')}</section>`:''}
 <section class="card nst" style="--w:8"><div class="hd"><h2>Dòng tin</h2><span class="mut">${tc?`<i class="tld"></i><span class="tlc" data-notr>${tlGio()}</span>`:`${L.length} bài`}</span></div><div class="nfl">${seg('p:tn',[['','Tất cả'],['w','Coin của tôi'],...K.map(k=>[k,NKN[k]]),['ru','Bài tổng hợp']],P.tn,'Loại tin')}</div><div>${L.slice(0,P.tm).map(x=>nRow(x)).join('')||`<p class="mut" style="margin-top:16px">${no}</p>`}</div>${L.length>P.tm?`<button data-seg="p:tm" data-v="${P.tm+20}">Xem thêm tin</button>`:''}</section>
 <div class="nsd" style="--w:4">${nExch()}${nVotes()}</div></div>
 ${H[0]?.w?how(`<p><b>Tin đứng đầu được chọn bằng phép cộng điểm:</b></p><div class="nxs">${H[0].w.map(w=>`<span>${esc(w[0])} ${w[1]>0?'+':'−'}${Math.abs(w[1])}</span>`).join('')}</div>
 <p>Loại tin cho từ 5 tới 30 điểm, mỗi báo cùng đưa thêm 25, coin lớn thêm 5 tới 15, số tiền lớn thêm 10 hoặc 15, sàn hủy niêm yết thêm 15, văn bản gốc của SEC hoặc Fed thêm 15. Bài tổng hợp và bình luận bị trừ 30 và nằm ở mục Bài tổng hợp. Điểm đo mức đáng đọc, không đo tin tốt hay xấu.</p>
 <p><b>Từ lúc có tin</b> là giá Binance bây giờ so với giá đúng phút tin đăng. Rê chuột hoặc chạm vào số để xem hai mức giá và Bitcoin cùng lúc. Giá đổi sau tin không có nghĩa là do tin. Coin không có trên Binance thì để trống.</p>
 <p><b>Tiêu đề tiếng Việt do máy dịch</b>, có kiểm tự động để con số khớp bản gốc, nhưng vẫn có thể sai ý. Bấm vào tin để đọc bài gốc.</p>
 <p><b>Binance</b> không có nguồn thông báo mở, nên web so danh sách cặp đang giao dịch giữa hai lần cập nhật: giờ hiện là giờ web nhìn thấy, chậm hơn thật tới khoảng một giờ. Cổ phiếu token hóa bị bỏ qua. Thông báo về margin, copy trade và đổi token cũng bị bỏ.</p>
 <p><b>Nguồn:</b> CoinDesk, The Block, Decrypt, DL News, cùng văn bản gốc của SEC và Fed. Cointelegraph chỉ dùng để đối chiếu: tin phải có báo khác cùng đưa mới hiện. Tiêu đề đoán giá, giật tít, xếp hạng bị bỏ. ${['CoinDesk','The Block','Decrypt','DL News','SEC','Fed'].filter(s=>!(X.src?.[s]&&X.at/1e3-X.src[s]<7200)).map(s=>`${s}: lần này chưa đọc được.`).join(' ')} Tin giữ 14 ngày, thông báo sàn giữ 30 ngày.</p>`):''}`}
