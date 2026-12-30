/* Chuyển động chung cho cả web: đổi trang, bấm nút, bảng con, menu. Máy bật "giảm chuyển động" thì bỏ hết. */
const MU=(()=>{
const calm=matchMedia('(prefers-reduced-motion:reduce)'),root=document.documentElement,VT=()=>document.startViewTransition&&!calm.matches&&!document.hidden;
const seen=e=>{const r=e?.getBoundingClientRect();return r&&r.width&&r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth};
// Chạy f mà không để hiệu ứng đổi màu của từng nút chen vào
const still=f=>{root.classList.add('nt');try{f()}finally{document.body.offsetWidth;root.classList.remove('nt')}};
/* pills: [[tên, hàm tìm nút đang chọn]] -> nút đang chọn trượt từ chỗ cũ sang chỗ mới */
let run=0,vt=null;
function go(f,pills=[],ms=180){if(!VT())return f();root.style.setProperty('--vd',ms+'ms');const id=++run,on=[];for(const e of document.querySelectorAll('[data-vtn]')){e.style.viewTransitionName='';delete e.dataset.vtn}
 const put=(n,e)=>{e.style.viewTransitionName=n;e.dataset.vtn=1;on.push(e)},drop=()=>{for(const e of on.splice(0)){e.style.viewTransitionName='';delete e.dataset.vtn}};
 const P=pills.map(([n,q])=>[n,q,q()]).filter(p=>seen(p[2]));for(const[n,,e]of P)put(n,e);
 const v=document.startViewTransition(()=>{drop();still(f);if(id==run)for(const[n,q]of P){const e=q();if(seen(e))put(n,e)}});
 vt=v;v.ready.catch(()=>{});v.finished.catch(()=>{}).then(()=>{if(vt==v)vt=null;if(id==run)drop()})}
/* Trong lúc chuyển cảnh, trình duyệt gửi mọi cú bấm vào thẻ html chứ không vào nút. Bấm giữa chừng thì dừng hiệu ứng rồi bấm hộ đúng nút dưới tay */
let fix=0;addEventListener('pointerdown',e=>{if(vt&&e.target==root){fix=e.timeStamp;vt.skipTransition()}},true);
addEventListener('click',e=>{if(!e.isTrusted||e.target!=root||!fix)return;fix=0;const hit=n=>{const t=document.elementFromPoint(e.clientX,e.clientY);if((!t||t==root)&&n)return requestAnimationFrame(()=>hit(n-1));if(!t||t==root)return;t.closest('input,select,textarea')?.focus();t.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,clientX:e.clientX,clientY:e.clientY}))};hit(4)},true);
/* Các khối của trang mới trồi nhẹ lên, khối trên trước khối dưới sau */
function enter(){if(calm.matches||document.hidden||!app.animate)return;[...app.children].filter(e=>e.getBoundingClientRect().top<innerHeight).slice(0,9).forEach((e,i)=>e.animate([{opacity:0,transform:'translateY(14px)'},{opacity:1,transform:'none'}],{duration:420,delay:i*40,easing:'cubic-bezier(.2,.7,.2,1)',fill:'backwards'}))}
// Trang phải đợi số liệu: khi nội dung thật thay dòng "Đang tải" thì cho trồi lên như trang thường
let wait=false;const loading=()=>app.children.length==1&&/^\s*(Đang|Loading|Connecting)/.test(app.textContent);
new MutationObserver(()=>{if(wait&&!loading()){wait=false;enter()}}).observe(app,{childList:true});
const page=f=>go(()=>{f();wait=loading();enter()},[['tabcur',()=>$('#tabs [aria-current]')],['subcur',()=>$('#subs [aria-current]')],['navcur',()=>$('#nav .ngr>a[aria-current]')],['txcur',()=>$('#tabx [aria-current]')]],240);
/* Nút lọc, nút xếp cột, ô chọn trong trang: để trình duyệt chụp cảnh cũ trước, rồi mới bấm thật, nên cũ tan dần vào mới */
let pass=false;const key=e=>e.tagName.toLowerCase()+Object.entries(e.dataset).filter(([k])=>k!='vtn'&&k!='t').map(([k,v])=>`[data-${k.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())}="${CSS.escape(v)}"]`).join('');
function redo(e,b,mk){if(pass||!VT())return;e.stopImmediatePropagation();e.preventDefault();const g=b.closest('.seg'),k=key(b),sx=g?.scrollLeft,cur=()=>[...document.querySelectorAll(k)].find(x=>x.matches('.seg [aria-pressed=true]')),t=e.target;let first=true;
 go(()=>{pass=true;try{(t.isConnected?t:document.querySelector(k)||t).dispatchEvent(mk())}finally{pass=false}const s=cur()?.closest('.seg');if(s&&sx)s.scrollLeft=sx},g?[['pill',()=>{if(first){first=false;return $('[aria-pressed=true]',g)}return cur()}]]:[])}
addEventListener('click',e=>{const b=e.target.closest?.('#app button[aria-pressed]:not(.star,.bdots button,[data-w]),#app th button,#thm');if(b)redo(e,b,()=>new MouseEvent('click',{bubbles:true,cancelable:true,clientX:e.clientX,clientY:e.clientY}))},true);
addEventListener('change',e=>{const b=e.target;if(b.matches?.('#app select'))redo(e,b,()=>new Event('change',{bubbles:true}))},true);
return{go,page,enter}})();
