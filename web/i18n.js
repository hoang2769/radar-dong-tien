// Tiếng Anh: dịch chữ ngay khi trang vẽ xong, trước khi hiện ra. Từ điển ở en.json: khóa là câu tiếng Việt, số thay bằng #, mã coin thay bằng @.
const lng=$('#lng');lng.textContent=LANG=='en'?'VI':'EN';lng.setAttribute('aria-label',LANG=='en'?'Chuyển sang tiếng Việt':'Switch to English');lng.onclick=()=>{put('lang',LANG=='en'?'vi':'en');location.reload()};
const MISS=new Map;let TRX=null;
const NUM=/[+−-]?\$?\d+(?:[.,]\d+)*(?: (?:nghìn tỷ|tỷ|triệu|tr|nghìn)(?![\p{L}])|[TBMK](?![\p{L}\d]))?%?/gu,VU={'nghìn tỷ':'T','tỷ':'B','triệu':'M','tr':'M','nghìn':'K'},VI_=/[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]/i;
const enNum=s=>{const m=s.match(/^(.*?)(?: (nghìn tỷ|tỷ|triệu|tr|nghìn))?(%?)$/),n=m[1];return(/,\d{3}(?!\d)/.test(n)&&!m[2]?n:n.replace(/\.(?=\d{3}(\D|$))/g,m[2]||/,/.test(n)?'':'.').replace(/,(?=\d+$)/,'.'))+(m[2]?VU[m[2]]:'')+m[3]};
const SYM=()=>SYM.s??=D?new Set(D.tokens.map(t=>t.s)):null,trC=new Map;
function tl1(s){if(trC.has(s))return trC.get(s);const T=TRX,a=s.trim();if(!a)return s;let r=T[a];if(r==null){const N=[],k=a.replace(NUM,x=>{N.push(enNum(x));return'#'}),put1=(t,A,c)=>{let i=0;return t.replace(c=='#'?/#(\d)?/g:/@(\d)?/g,(m,d)=>A[d?d-1:i++]??'')};r=T[k];if(r!=null)r=put1(r,N,'#');else{const Y=[],S=SYM(),k2=S?k.replace(/[A-Z0-9]{2,}/g,x=>S.has(x)?(Y.push(x),'@'):x):k;r=T[k2];if(r!=null)r=put1(put1(r,N,'#'),Y,'@');else{const vi=VI_.test(k2);if(vi)MISS.set(k2,a);r=vi&&N.length?put1(k,N,"#"):a}}}
 r=s.replace(a,()=>r);trC.set(s,r);return r}
const trT=s=>s.includes('\n')?s.split('\n').map(tl1).join('\n'):tl1(s);
function trN(n){if(n.nodeType==3){if(n.parentElement?.closest('[data-notr],script,style'))return;const v=n.nodeValue,r=trT(v);if(r!=v)n.nodeValue=r;return}if(n.nodeType!=1)return;for(const k of['aria-label','placeholder','title'])for(const e of n.hasAttribute(k)?[n,...n.querySelectorAll(`[${k}]`)]:n.querySelectorAll(`[${k}]`)){const v=e.getAttribute(k),r=trT(v);if(r!=v)e.setAttribute(k,r)}
 const w=document.createTreeWalker(n,4);let t;while(t=w.nextNode())trN(t)}
if(LANG=='en')fetch('en.json',{cache:'no-cache'}).then(r=>r.ok?r.json():{}).catch(()=>({})).then(j=>{TRX=j;const ob=new MutationObserver(L=>{for(const m of L)if(m.type=='characterData')trN(m.target);else m.addedNodes.forEach(trN);ob.takeRecords()});trN(document.body);ob.observe(document.body,{childList:true,subtree:true,characterData:true})});
