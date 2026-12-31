// Cho web chạy như app: có mạng thì luôn lấy bản mới, mất mạng thì mở bản đã lưu lần trước.
// Không dùng bản lưu khi đang có mạng, để không bao giờ xem nhầm số cũ hay lẫn hai phiên bản mã.
const VO='kba-vo-1',DL='kba-dl-1',goc=new URL('./',self.location).href,khoa=u=>{const x=new URL(u);x.search='';x.hash='';return x.href};
self.addEventListener('install',e=>e.waitUntil((async()=>{const c=await caches.open(VO),r=await fetch('./',{cache:'no-cache'}),t=await r.clone().text();await c.put(goc,r);
 const L=[...t.matchAll(/(?:src|href)="([^"#:]+)"/g)].map(m=>m[1]);await Promise.all([...new Set([...L,'en.json'])].map(async f=>{const u=new URL(f,goc).href,r=await fetch(u,{cache:'no-cache'});if(!r.ok)throw Error(f);await c.put(khoa(u),r)}));await self.skipWaiting()})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const k of await caches.keys())if(k.startsWith('kba-')&&k!=VO&&k!=DL)await caches.delete(k);await self.clients.claim()})()));
const luu=(ten,k,r)=>caches.open(ten).then(c=>c.put(k,r)).catch(()=>{});
self.addEventListener('fetch',e=>{const q=e.request,u=new URL(q.url);if(q.method!='GET'||q.headers.has('range'))return;
 if(/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)){e.respondWith(caches.match(q.url).then(c=>c||fetch(q).then(r=>{if(r.ok||r.type=='opaque')e.waitUntil(luu(VO,q.url,r.clone()));return r})));return}
 if(!u.href.startsWith(goc))return;const p=u.href.slice(goc.length).split(/[?#]/)[0];if(p.startsWith('api/')||p=='sw.js')return;
 // Số liệu riêng từng coin rất nhiều tệp, không lưu
 const ten=p.startsWith('data/')?DL:VO,nho=!/^data\/(gom|so)\//.test(p),k=q.mode=='navigate'?goc:khoa(q.url);
 e.respondWith(fetch(q).then(r=>{if(r.status==200&&nho&&r.type=='basic')e.waitUntil(luu(ten,k,r.clone()));return r},async x=>{const c=await caches.match(k);if(c)return c;throw x}))});
