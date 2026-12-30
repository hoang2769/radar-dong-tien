// Mọi bảng trong trang: bấm tiêu đề cột để sắp xếp, bấm lần 3 để về thứ tự ban đầu.
// Bảng có data-lim chỉ hiện từng ấy dòng, nhưng sắp xếp trên toàn bộ dòng.
const Sort=(()=>{const mem=new Map,open=new Set;
 const M=[['nghìn tỷ',1e12],['tỷ',1e9],['triệu',1e6],['tr',1e6],['nghìn',1e3]],U={giây:1/60,phút:1,giờ:60,ngày:1440,tháng:43200,năm:525600};
 // Đọc số viết kiểu Việt Nam: "$1,2 tỷ", "−3,5%", "▼ 2,1%", "28/12/2026", "5 tháng"
 // Ngày không ghi năm thì lấy năm gần hôm nay nhất, để 3/1 đứng sau 28/12
 const near=(mo,d,rest)=>{const n=new Date;let y=n.getUTCFullYear();const g=(Date.UTC(y,mo,d)-n)/864e5;if(g>183)y--;else if(g<-183)y++;return Date.UTC(y,mo,d)+clock(rest)},clock=s=>{const m=s.match(/(\d{1,2}):(\d{2})(?:\s*([AP])M)?/);return m?((+m[1]%(m[3]?12:24)+(m[3]=='P'?12:0))*60+ +m[2])*6e4:0};
 const WORD={'vừa xong':0,'hôm nay':0,'ngày mai':1440,'just now':0,today:0,tomorrow:1440},NONE=/^(–|-|chưa có|chưa rõ|theo giá|none yet|unknown|at price|not yet)$/i;
 const EM={T:1e12,B:1e9,M:1e6,K:1e3},valE=s=>{let m=s.match(/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}(, \d{4})?/);if(m)return m[2]?Date.parse(m[0]+' UTC')+clock(s.slice(m[0].length)):near(new Date(m[0]+', 2000 UTC').getUTCMonth(),+m[0].match(/\d+/)[0],s.slice(m[0].length));m=s.match(/^(?:[a-z]+ )?([+−\-▲▼ ]*)\$?(\d[\d,]*(?:\.\d+)?)([TBMK](?![a-z]))?\s*(.*)$/s);if(!m)return NaN;let v=+m[2].replace(/,/g,'')*(EM[m[3]]||1);const u=m[4].match(/^(second|minute|hour|day|month|year|min|hr|h|d)(?![a-z]{3})s?/);if(u)v*={second:1/60,minute:1,min:1,hour:60,hr:60,h:60,d:1440,day:1440,month:43200,year:525600}[u[1]];return/[−\-▼]/.test(m[1])?-v:v};
 const val=s=>{s=s.replace(/\u00a0/g,' ').trim();if(!s||NONE.test(s))return null;const wd=WORD[s.toLowerCase()];if(wd!=null)return wd;if(typeof LANG!='undefined'&&LANG=='en')return valE(s);let m=s.match(/^(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?(?!\d)/);if(m&&(m[3]||+m[2]<=12&&!/^\d+\/\d+$/.test(s)))return m[3]?Date.UTC(+m[3],m[2]-1,m[1])+clock(s):near(m[2]-1,+m[1],s.slice(m[0].length));
  m=s.match(/^(dưới |từ |khoảng )?([+−\-▲▼ ]*)\$?([\d.]+(?:,\d+)?)\s*(.*)$/s);if(!m)return NaN;let v=+m[3].replace(/\./g,'').replace(',','.');const r=m[4],x=M.find(k=>new RegExp('^'+k[0]+'(?![\\p{L}])','u').test(r));if(x)v*=x[1];else{const u=r.match(/^(\p{L}+)/u);if(u&&U[u[1]])v*=U[u[1]]}return/[−\-▼]/.test(m[2])?-v:v};
 const txt=c=>!c?'':c.dataset.v??(c.querySelector('.tk a,.tk b,a,b')&&c.classList.contains('name')?c.querySelector('.tk a,.tk b,a,b').textContent:c.textContent).trim();
 const id=(t,i)=>location.hash+'|'+[...t.tHead.rows[0].cells].map(c=>c.dataset.h??c.textContent).join('|')+'|'+(t.closest('details')?[...app.querySelectorAll('table')].indexOf(t):'');
 function apply(t){const k=id(t),s=mem.get(k),B=t.tBodies[0],R=[...B.rows];if(R.length>1){R.forEach((r,i)=>r._i??=i);
   if(s){const L=R.map(r=>{const x=txt(r.cells[s.c]),v=val(x);return{r,x,v}}),num=L.filter(o=>o.v!==null).every(o=>!Number.isNaN(o.v));
    L.sort((a,b)=>{const na=a.v===null,nb=b.v===null;if(na||nb)return na-nb||a.r._i-b.r._i;return(num?a.v-b.v:a.x.localeCompare(b.x,'vi',{numeric:true}))*s.d||a.r._i-b.r._i});L.forEach(o=>B.append(o.r))}
   else if(R.some((r,i)=>r._i!=i))R.sort((a,b)=>a._i-b._i).forEach(r=>B.append(r))}
  const lim=+t.dataset.lim||0,all=open.has(k);if(lim){[...B.rows].forEach((r,i)=>r.hidden=!all&&i>=lim);let b=t.closest('.scroll').nextElementSibling;if(R.length>lim){if(!b?.matches('.more')){b=document.createElement('button');b.className='more';t.closest('.scroll').after(b)}const s=all?'Thu gọn':`Hiện cả ${R.length} dòng`;if(b.textContent!=s)b.textContent=s;b._t=t}}
  [...t.tHead.rows[0].cells].forEach((h,i)=>{const b=h.querySelector('.sh');if(!b)return;const on=s?.c==i;on?h.setAttribute('aria-sort',s.d<0?'descending':'ascending'):h.removeAttribute('aria-sort');b.lastChild.textContent=on?s.d<0?' ↓':' ↑':' ↕'})}
 function setup(t){if(t._s||!t.tHead||!t.tBodies[0])return;t._s=1;const H=[...t.tHead.rows[0].cells];if(!H.length||H.some(h=>h.querySelector('button'))||H[0].textContent=='Chỉ số')return;const R=[...t.tBodies[0].rows];if(R.length<2&&!R[0]?.hidden)return;
  H.forEach((h,i)=>{const s=h.textContent.trim();h.dataset.h=s;if(!s||!R.some(r=>txt(r.cells[i])))return;const b=document.createElement('button');b.className='sh';b.append(...h.childNodes);b.append(Object.assign(document.createElement('span'),{ariaHidden:'true'}));h.append(b)});apply(t);
  if(foc&&foc[0]==id(t)){H[foc[1]]?.querySelector('.sh')?.focus({preventScroll:true})}}
 let foc=null;
 const scan=()=>{app.querySelectorAll('table').forEach(setup);ob.takeRecords()},ob=new MutationObserver(scan);ob.observe(app,{childList:true,subtree:true});
 app.addEventListener('focusin',e=>{const h=e.target.closest('.sh')?.closest('th');foc=h?[id(h.closest('table')),h.cellIndex]:null});
 app.addEventListener('click',e=>{const b=e.target.closest('.sh'),m=e.target.closest('.more');if(m){const k=id(m._t);open.has(k)?open.delete(k):open.add(k);apply(m._t);ob.takeRecords();return}if(!b)return;
  const h=b.closest('th'),t=h.closest('table'),c=h.cellIndex,k=id(t),s=mem.get(k),vs=[...t.tBodies[0].rows].map(r=>val(txt(r.cells[c]))).filter(v=>v!==null),first=vs.every(v=>!Number.isNaN(v))?-1:1;
  if(s?.c!=c)mem.set(k,{c,d:first});else if(s.d==first)mem.set(k,{c,d:-first});else mem.delete(k);const y=scrollY;apply(t);ob.takeRecords();scrollTo(0,y)});
 scan();return{val}})();
