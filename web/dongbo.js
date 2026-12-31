// Đồng bộ danh mục giữa các máy của bạn. Mọi thứ được mã hóa ngay trên máy bằng một chìa ngẫu nhiên 256 bit;
// chìa chỉ nằm trên các máy đã nối và trong mã quét, không gửi lên máy chủ. Máy chủ (maychu/worker.js) chỉ giữ gói đã mã hóa và số thứ tự bản.
// Trạng thái lưu ở 'dongbo': k chìa, ma tên gói, id máy này, l loại máy, ban bản đã khớp, moc dấu vân tay từng phần lúc khớp, sua giờ sửa cuối, may các máy.
const DBK=['port','me','watch','locs'],DBR0={me:{cap:1000,risk:1,pos:[],done:[]},port:{cash:0,max:25,h:[]},watch:[],locs:[]};
let dbXung=null,dbDang=false,dbLai=false,dbIm=0,dbHen=0,dbLoi='',dbLuc=0,dbBao='',dbXem='',dbMoi='',dbKhacK=false;
const dbS=()=>mem('dongbo',null),dbGhi=s=>put('dongbo',s),dbTen=l=>l=='pc'?'Máy tính':'Điện thoại',dbLoai=()=>matchMedia('(pointer:coarse)').matches?'dt':'pc',dbUrl=k=>location.origin+location.pathname+'#dongbo-'+k;
/* Dấu vân tay để biết phần nào đã đổi, không dùng cho bảo mật */
const dbDau=v=>{const s=JSON.stringify(v);let a=0xdeadbeef,b=0x41c6ce57;for(let i=0;i<s.length;i++){const c=s.charCodeAt(i);a=Math.imul(a^c,2654435761);b=Math.imul(b^c,1597334677)}a=Math.imul(a^a>>>16,2246822507)^Math.imul(b^b>>>13,3266489909);b=Math.imul(b^b>>>16,2246822507)^Math.imul(a^a>>>13,3266489909);return(b>>>0).toString(36)+(a>>>0).toString(36)+s.length.toString(36)},
 dbMoc=x=>Object.fromEntries(DBK.map(k=>[k,dbDau(x[k])])),
 // Đọc từ bộ nhớ máy chứ không từ biến của trang, để tab mở lâu không gửi bản cũ
 dbNay=()=>toiClean({me:mem('me',ME),port:mem('port',PF),watch:mem('watch',[]),locs:mem('locs',[])});
const dbB=a=>{let t='';for(let i=0;i<a.length;i+=8192)t+=String.fromCharCode(...a.subarray(i,i+8192));return btoa(t)},dbU=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0)),dbT=s=>new TextEncoder().encode(s),
 dbKey=k=>crypto.subtle.importKey('raw',dbU(k),'AES-GCM',false,['encrypt','decrypt']),dbMa=async k=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',dbT('kba-dong-bo|'+k)))].slice(0,16).map(b=>b.toString(16).padStart(2,'0')).join('');
async function dbGoi(S,o){const iv=crypto.getRandomValues(new Uint8Array(12));return{iv:dbB(iv),d:dbB(new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:dbT(S.ma)},await dbKey(S.k),dbT(JSON.stringify(o)))))}}
async function dbMo(S,g){const o=JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:dbU(g.iv),additionalData:dbT(S.ma)},await dbKey(S.k),dbU(g.d)))),m={};
 for(const[i,v]of Object.entries(o.may||{}).slice(0,12))if(/^\w{4,12}$/.test(i)&&v)m[i]={l:v.l=='pc'?'pc':'dt',t:+v.t||0};return{x:toiClean(o.x||{}),may:m}}

/* Danh mục vừa đổi trên máy này: put() trong app.js gọi tới */
function dbDoi(k){if(dbIm||!DBK.includes(k)||khDong())return;const S=dbS();if(!S)return;S.sua=Date.now();dbGhi(S);clearTimeout(dbHen);dbHen=setTimeout(()=>{dbHen=0;dbKhop()},1200)}
/* Thay dữ liệu trên máy bằng bản đã gộp */
function dbDung(x){const L=dbNay();if(DBK.every(k=>dbDau(L[k])==dbDau(x[k])))return;dbIm++;try{toiUse(JSON.parse(JSON.stringify(x)))}finally{dbIm--}
 // Đang gõ dở thì không vẽ lại trang, kẻo mất chữ
 const h=location.hash.slice(1),go=document.activeElement?.matches?.('#app input,#app select,#app textarea')||['#pt','#pq','#pe','#tadd'].some(i=>$(i)?.value)||h=='mine'&&DR||$('.khx')||document.querySelector('dialog[open]');
 if(!go&&['','overview','port','mine'].includes(h))keep(route)}
const dbTrong=(k,v)=>k=='port'?!v.h.length&&!v.cash:!v.pos.length&&!v.done.length;
/* Gộp theo từng phần: phần chỉ một bên đổi thì lấy bên đó. Coin theo dõi và bộ lọc thì gộp cả hai. Danh mục hoặc lệnh đổi ở cả hai máy thì hỏi. */
function dbGop(S,L,R,giu){const x={},hoi=[];for(const k of DBK){const l=dbDau(L[k]),r=dbDau(R[k]);if(l==r||l==S.moc[k])x[k]=R[k];else if(r==S.moc[k])x[k]=L[k];
  else if(k=='watch')x[k]=[...new Set([...R[k],...L[k]])];
  else if(k=='locs'){const o=[...R[k]];for(const f of L[k]){const c=o.find(y=>y.n==f.n);if(!c)o.push(f);else if(dbDau(c)!=dbDau(f)&&!o.some(y=>y.n==f.n+' 2'))o.push({...f,n:f.n+' 2'})}x[k]=o}
  else if(S.dk&&dbTrong(k,L[k]))x[k]=R[k];else if(S.dk&&dbTrong(k,R[k]))x[k]=L[k];
  else if(giu)x[k]=(giu=='day'?L:R)[k];else hoi.push(k)}return{x,hoi}}
const dbNhanBan=(S,x,R,may,ban)=>{const T={...S,ban,moc:dbMoc(R),may};dbDung(x);dbGhi(T);return T};
async function dbKhop(){if(dbDang){dbLai=true;return}if(!dbS()||khDong()||!kbL.p||!crypto.subtle)return;dbDang=true;
 try{await(navigator.locks?navigator.locks.request('kba-dongbo',dbLam):dbLam());dbLoi=''}catch(e){dbLoi=e.message||'Máy chủ trợ lý đang lỗi.'}finally{dbDang=false;dbVe();if(dbLai){dbLai=false;setTimeout(dbKhop,300)}}}
async function dbLam(){for(let i=0;i<5;i++){let S=dbS();if(!S)return;const ma=S.ma,r=await kbGoi(`/dongbo?ma=${ma}&ban=${S.ban}`,0,'GET');if(r.khac||!r.ban)return dbRoi(ma,r.khac?'Đồng bộ đã được bật lại từ máy khác. Quét mã mới ở máy đó để nối tiếp.':'Đồng bộ đã được tắt ở máy khác. Danh mục trên máy này vẫn còn.');
  if(r.goi){let g;try{g=await dbMo(S,r.goi)}catch{throw Error('Không mở được gói đồng bộ.')}S=dbS();if(S?.ma!=ma||khDong())return;
   const{x,hoi}=dbGop(S,dbNay(),g.x);if(hoi.length){dbXung={R:g.x,may:g.may,ban:r.ban};dbXem='';dbLoi='';return dbVe(1)}S=dbNhanBan(S,x,g.x,g.may,r.ban)}
  dbXung=null;const L=dbNay(),m=dbMoc(L);if(!S.dk&&DBK.every(k=>m[k]==S.moc[k])){dbLuc=Date.now();return}
  const may={...S.may,[S.id]:{l:S.l,t:S.sua||0}},goi=await dbGoi(S,{v:1,x:L,may}),w=await kbGoi('/dongbo',{ma,ban:S.ban,goi});if(w.xung)continue;if(!w.ban)return dbRoi(ma,'Đồng bộ đã được tắt ở máy khác. Danh mục trên máy này vẫn còn.');
  S=dbS();if(S?.ma!=ma||khDong())return;dbGhi({...S,ban:w.ban,moc:m,may,dk:0});dbLuc=Date.now()}}
function dbRoi(ma,ly){const S=dbS();if(S&&S.ma!=ma)return;dbGhi(null);dbXung=null;dbXem='';dbBao=ly||'';dbVe(1)}
/* Bật ở máy đầu tiên */
async function dbBat(moi){const k=b64r(crypto.getRandomValues(new Uint8Array(32))),S={k,ma:await dbMa(k),id:Math.random().toString(36).slice(2,10).padEnd(8,'0'),l:dbLoai(),ban:0,sua:Date.now()},L=dbNay(),may={[S.id]:{l:S.l,t:S.sua}},r=await kbGoi('/dongbo',{ma:S.ma,ban:0,goi:await dbGoi(S,{v:1,x:L,may}),...moi&&{moi:1}});
 if(!r.ban||r.xung){dbKhacK=true;return}dbKhacK=false;dbBao='';dbGhi({...S,ban:1,moc:dbMoc(L),may});dbLuc=Date.now();dbXem='qr';dbDoi('port')}
/* Nối máy này bằng mã của máy kia */
async function dbNoi(k){const S={k,ma:await dbMa(k),id:Math.random().toString(36).slice(2,10).padEnd(8,'0'),l:dbLoai(),ban:0,sua:0,may:{},moc:dbMoc(DBR0),dk:1},r=await kbGoi(`/dongbo?ma=${S.ma}&ban=0`,0,'GET');if(!r.ban)throw Error('Mã này không còn dùng được. Lấy mã mới ở máy kia.');await dbMo(S,r.goi).catch(()=>{throw Error('Không mở được gói đồng bộ.')});
 dbGhi(S);dbXung=null;dbBao='';dbMoi='';dbXem='';dbKhacK=false;await dbKhop();if(dbLoi)throw Error(dbLoi)}
function dbChon(giu){const S=dbS(),X=dbXung;if(!S||!X)return;const L=dbNay(),{x}=dbGop(S,L,X.R,giu);put('truoc',{v:1,...(giu=='day'?X.R:L)});dbXung=null;const T=dbNhanBan(S,x,X.R,X.may,X.ban);if(giu=='day')dbGhi({...T,sua:Date.now()});dbVe(1);dbKhop()}

/* Mã quét QR tự vẽ trên máy, chìa không đi qua dịch vụ nào. Cố định cỡ 6, mức sửa lỗi M, tối đa 106 ký tự */
const b64r=a=>btoa(String.fromCharCode(...a)).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
function dbQR(s){const B=dbT(s);if(B.length>106)return'';const N=41,bit=[],add=(v,n)=>{for(let i=n-1;i>=0;i--)bit.push(v>>i&1)};add(4,4);add(B.length,8);B.forEach(b=>add(b,8));add(0,Math.min(4,864-bit.length));while(bit.length%8)bit.push(0);
 const d=[];for(let i=0;i<bit.length;i+=8)d.push(parseInt(bit.slice(i,i+8).join(''),2));for(let i=0;d.length<108;i++)d.push(i%2?17:236);
 const E=[],G=[];for(let i=0,x=1;i<255;i++){E[i]=x;G[x]=i;x<<=1;if(x>255)x^=285}const mul=(a,b)=>a&&b?E[(G[a]+G[b])%255]:0;let g=[1];for(let i=0;i<16;i++){const n=Array(g.length+1).fill(0);g.forEach((c,j)=>{n[j]^=c;n[j+1]^=mul(c,E[i])});g=n}
 const K=[0,1,2,3].map(i=>d.slice(i*27,i*27+27)),C=K.map(k=>{const r=[...k,...Array(16).fill(0)];for(let i=0;i<27;i++){const c=r[i];if(c)g.forEach((v,j)=>r[i+j]^=mul(v,c))}return r.slice(27)}),out=[];for(let i=0;i<27;i++)K.forEach(k=>out.push(k[i]));for(let i=0;i<16;i++)C.forEach(k=>out.push(k[i]));
 const M=Array.from({length:N},()=>Array(N).fill(0)),F=Array.from({length:N},()=>Array(N).fill(0)),set=(x,y,v)=>{if(x>=0&&y>=0&&x<N&&y<N){M[y][x]=v?1:0;F[y][x]=1}};
 for(let i=0;i<N;i++){set(6,i,i%2==0);set(i,6,i%2==0)}for(const[x,y]of[[3,3],[N-4,3],[3,N-4]])for(let a=-4;a<5;a++)for(let b=-4;b<5;b++){const m=Math.max(Math.abs(a),Math.abs(b));set(x+a,y+b,m!=2&&m!=4)}for(let a=-2;a<3;a++)for(let b=-2;b<3;b++)set(34+a,34+b,Math.max(Math.abs(a),Math.abs(b))!=1);
 const f=i=>0x5412>>i&1;for(let i=0;i<6;i++)set(8,i,f(i));set(8,7,f(6));set(8,8,f(7));set(7,8,f(8));for(let i=9;i<15;i++)set(14-i,8,f(i));for(let i=0;i<8;i++)set(N-1-i,8,f(i));for(let i=8;i<15;i++)set(8,N-15+i,f(i));set(8,N-8,1);
 let i=0;for(let r=N-1;r>0;r-=2){if(r==6)r=5;for(let v=0;v<N;v++)for(let j=0;j<2;j++){const x=r-j,y=(r+1&2)==0?N-1-v:v;if(F[y][x])continue;const b=i<1376?out[i>>3]>>7-(i&7)&1:0;i++;M[y][x]=b^((x+y)%2==0?1:0)}}
 return`<svg viewBox="-2 -2 ${N+4} ${N+4}" shape-rendering="crispEdges" role="img" aria-label="Mã quét"><path d="${M.map((w,y)=>w.map((v,x)=>v?`M${x} ${y}h1v1h-1z`:'').join('')).join('')}" fill="#0b0b0b"/></svg>`}

/* Hình */
const dbDf=`<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><linearGradient id="dbg" x2="0" y2="1"><stop stop-color="#8a8a8a"/><stop offset=".4" stop-color="#2a2a2a"/><stop offset="1" stop-color="#060606"/></linearGradient><linearGradient id="dbo" x2="0" y2="1"><stop stop-color="#ffc069"/><stop offset="1" stop-color="#f7831a"/></linearGradient><linearGradient id="dbs" x2="1" y2="1"><stop stop-color="#fff" stop-opacity=".5"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient><filter id="dbf" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dy="4" stdDeviation="4" flood-opacity=".4"/></filter></defs></svg>`,
 dbPc=`<svg viewBox="0 0 96 80" aria-hidden="true"><g filter="url(#dbf)"><path d="M40 56h16l3 12H37z" fill="url(#dbg)"/><rect x="28" y="66" width="40" height="6" rx="3" fill="url(#dbg)"/><rect x="6" y="6" width="84" height="54" rx="8" fill="url(#dbg)"/><rect x="11" y="11" width="74" height="42" rx="4" fill="#0b0b0b"/><path d="M18 43l14-12 10 7 16-17 20 10" fill="none" stroke="url(#dbo)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><path d="M11 15a4 4 0 0 1 4-4h40L31 53H15a4 4 0 0 1-4-4z" fill="url(#dbs)" opacity=".45"/></g></svg>`,dbPh=`<svg viewBox="0 0 60 80" aria-hidden="true"><g filter="url(#dbf)"><rect x="11" y="4" width="38" height="70" rx="9" fill="url(#dbg)"/><rect x="15" y="8" width="30" height="62" rx="6" fill="#0b0b0b"/><rect x="25" y="11" width="10" height="3" rx="1.5" fill="#444"/><path d="M19 48l7-8 6 4 9-12" fill="none" stroke="url(#dbo)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><path d="M15 14a6 6 0 0 1 6-6h16L20 58h-5z" fill="url(#dbs)" opacity=".45"/></g></svg>`,dbLk=c=>`<svg viewBox="0 0 48 52" aria-hidden="true"><g filter="url(#dbf)"><path d="M14 24v-8a10 10 0 0 1 20 0v8" fill="none" stroke="#b9b9b9" stroke-width="5"/><rect x="6" y="22" width="36" height="26" rx="7" fill="url(#${c?'dbo':'dbg'})"/><circle cx="24" cy="33" r="4" fill="${c?'#1a1a1a':'#f79a35'}"/><path d="M22.500 34h3v7h-3z" fill="${c?'#1a1a1a':'#f79a35'}"/><path d="M6 29a7 7 0 0 1 7-7h18L17 48h-4a7 7 0 0 1-7-7z" fill="url(#dbs)" opacity=".5"/></g></svg>`,
 dbHinh=l=>l=='pc'?dbPc:dbPh,dbMay=(l,x)=>`<span>${dbHinh(l)}<small>${dbTen(l)}</small>${x?`<em>${x}</em>`:''}</span>`,
 dbNut=(k,t,c='')=>`<button data-db="${k}"${c?` class="${c}"`:''}>${t}</button>`,
 dbNoiHinh=S=>{if(!S)return`<div class="dbp">${dbMay('pc')}<i></i><span class="dbl">${dbLk(0)}<small>Mã hóa</small></span><i></i>${dbMay('dt')}</div>`;const O=Object.entries(S.may||{}).filter(([i])=>i!=S.id).sort((a,b)=>b[1].t-a[1].t),o=O[0]?.[1],me=[S.l,'Máy này'],ot=o?[o.l,o.t?ago(o.t):'Đã nối']:[S.l=='pc'?'dt':'pc','Chưa nối'],A=me[0]!='pc'&&ot[0]=='pc'?[ot,me]:[me,ot];
  return`<div class="dbp${o?' on':''}">${dbMay(...A[0])}<i></i><span class="dbl">${dbLk(o?1:0)}<small>Mã hóa</small></span><i></i>${dbMay(...A[1])}</div>${O.length>1?`<small class="mut" id="dbn5">Và ${O.length-1} máy khác.</small>`:''}`},
 dbVao=n=>`<form id="dbf"><label for="dbk">${n}</label><div class="ctl"><input id="dbk" type="password" autocomplete="current-password" required><button class="pri">Tiếp tục</button></div></form>`,
 dbCach=()=>`<details class="how" id="dbcach"><summary>Cách khác</summary><div><p>Chép đường dẫn này, tự gửi cho mình rồi mở trên máy kia. Danh mục, lệnh, coin theo dõi và bộ lọc sẽ sang theo.</p><div class="ctl"><button id="tcopy">Chép đường dẫn</button><a class="mo" href="#nhan">Dán đường dẫn</a><span class="mut" id="tcok" role="status"></span></div><input id="tlink" readonly hidden aria-label="Đường dẫn"><small class="mut" id="dbn6">Đường dẫn chứa danh mục của bạn, đừng gửi cho người khác.</small></div></details>`,
 dbHoan=()=>mem('truoc',null)?'<button id="tundo">Lấy lại bản đã cất</button>':'',dbTB=()=>`<p class="dn" id="dbe" role="alert"${dbLoi?'':' hidden'}>${esc(dbLoi)}</p>`;
const dbDem=x=>{const s=x.port.h.map(h=>TK(h.id)?.s||h.id.toUpperCase().slice(0,8)),n=x.me.pos.length+x.me.done.length;return`<strong><span class="num">${s.length}</span> coin</strong><span class="dbn" data-notr>${esc(s.slice(0,4).join(', '))}${s.length>4?'…':''}</span>${n?`<small><span class="num">${n}</span> <span>lệnh</span></small>`:''}`};
function dbThan(){const S=dbS();if(!crypto.subtle)return`<div class="hd"><h2>Đồng bộ danh mục</h2></div><p>Trình duyệt này không hỗ trợ mã hóa.</p>${dbCach()}`;
 if(S&&dbXung){const X=dbXung,O=Object.entries(X.may).filter(([i])=>i!=S.id).sort((a,b)=>b[1].t-a[1].t)[0]?.[1]||{l:S.l=='pc'?'dt':'pc',t:0},g=t=>t?`<small class="mut"><span>Đã sửa</span> <span>${sGio(t)}</span></small>`:'',o=(v,l,h,x,t,c)=>`<label><input type="radio" name="dbg" value="${v}"${c?' checked':''}>${dbHinh(l)}<b>${h}</b>${dbDem(x)}${g(t)}</label>`,d=(S.sua||0)>=O.t;
  return`<div class="hd"><h2>Chọn bản muốn giữ</h2></div><p>Hai máy đang có danh mục khác nhau.</p><div class="dbc">${o('day',S.l,'Máy này',dbNay(),S.sua,d)}${o('kia',O.l,O.l==S.l?'Máy kia':dbTen(O.l),X.R,O.t,!d)}</div>${dbNut('giu','Giữ bản đang chọn','pri dbw')}${dbTB()}<small class="mut" id="dbn3">Bản kia được cất lại, lấy lại lúc nào cũng được.</small>`}
 if(S&&!kbL.p)return`<div class="hd"><h2>Đồng bộ danh mục</h2><span class="dbk dbz"><i></i>Đang dừng</span></div>${dbNoiHinh(S)}${dbVao('Nhập mật khẩu trợ lý để đồng bộ tiếp')}${dbTB()}<div class="ctl">${dbNut('tat1','Tắt đồng bộ')}</div>${dbCach()}`;
 if(S&&dbXem=='qr'){const u=dbUrl(S.k),q=dbQR(u);return`<div class="hd"><h2>Thêm máy</h2></div><div class="dbqr">${q?`<div class="dbq">${q}</div>`:''}<div class="dbqt"><b>Mở máy ảnh điện thoại, quét mã này</b><p class="mut">Nhập mật khẩu trợ lý nếu máy đó chưa mở, danh mục sẽ sang theo.</p><p class="mut">Nối app trên iPhone hoặc máy tính thì bấm Chép mã rồi dán ở máy đó.</p><div class="ctl">${dbNut('chep','Chép mã')}${dbNut('xong','Xong')}<span class="mut" id="dbok" role="status"></span></div><input id="dbl" readonly hidden aria-label="Mã"><small class="mut" id="dbn4">Ai có mã này và mật khẩu trợ lý sẽ xem được danh mục. Đừng chụp gửi cho người khác.</small></div></div>`}
 if(S)return`<div class="hd"><h2>Đồng bộ danh mục</h2>${dbLoi?'<span class="dbk dbz"><i></i>Chưa gửi được</span>':dbLuc?'<span class="dbk"><i></i>Đã khớp</span>':'<span class="dbk dbz"><i></i>Đang khớp…</span>'}</div>${dbNoiHinh(S)}${dbTB()}<small class="mut" id="dbn1">${dbLuc?`<span>Khớp lần cuối</span> <span>${ago(dbLuc)}</span>. `:''}<span>Mất mạng thì tự gửi lại sau.</span></small>
  ${dbXem=='tat'?`<p>Danh mục trên từng máy vẫn còn.</p><div class="ctl">${dbNut('tat1','Tắt máy này')}${dbNut('tatca','Tắt mọi máy')}${dbNut('xong','Thôi')}</div>`:`<div class="ctl">${dbNut('them','Thêm máy')}${dbNut('hoitat','Tắt đồng bộ')}${dbHoan()}</div>`}${dbCach()}`;
 const ly=dbBao?`<p id="dbly">${dbBao}</p>`:'';
 if(dbXem=='vao'&&!kbL.p)return`<div class="hd"><h2>Đồng bộ danh mục</h2></div>${dbNoiHinh()}${dbVao('Nhập mật khẩu trợ lý')}${dbTB()}`;
 if(dbKhacK)return`<div class="hd"><h2>Đồng bộ danh mục</h2></div>${dbNoiHinh()}<p>Đã bật ở máy khác. Mở web ở máy đó, bấm Thêm máy rồi quét mã.</p><div class="ctl"><a class="mo" href="#dongbo">Dán mã</a>${dbNut('batlai','Bật lại từ máy này')}</div>${dbTB()}`;
 return`<div class="hd"><h2>Đồng bộ danh mục</h2></div>${dbNoiHinh()}${ly||'<p>Sửa ở máy nào, máy kia tự có.</p>'}${dbNut('bat','Bật đồng bộ','pri dbw')}${dbTB()}<div class="ctl"><a class="mo" href="#dongbo">Đã bật ở máy khác, dán mã</a>${dbHoan()}</div><small class="mut" id="dbn2">Danh mục được mã hóa trên máy này rồi mới gửi. Máy chủ không đọc được.</small>${dbCach()}`}
const toiMang=()=>`<section class="card" id="tmang">${dbDf}<div id="dbt">${dbThan()}</div></section>`;
/* Trang nhận: mở từ mã quét, hoặc dán mã */
function dbTrang(m){if(m!=null){dbMoi=/^[\w-]{43}$/.test(m)?m:'';if(m&&!dbMoi)dbLoi='Mã bị thiếu hoặc hỏng. Hãy chép lại từ máy kia.';history.replaceState(null,'','#dongbo')}
 if(khDong()){if(dbMoi)khCho='db|'+dbMoi;return khMo()}head('Đồng bộ danh mục','Nối với máy khác của bạn');
 app.innerHTML=`<section class="card" id="tmang">${dbDf}<div id="dbt">${dbNoiHinh()}${!dbMoi?`<form id="dbd"><label for="dbm">Dán mã chép từ máy kia</label><div class="ctl"><input id="dbm" autocomplete="off" autocapitalize="off" spellcheck="false" required><button class="pri">Tiếp tục</button></div></form>`:dbS()?`<p>Máy này đang đồng bộ rồi. Nối theo mã mới?</p><div class="ctl">${dbNut('noi','Nối theo mã mới','pri')}<a class="mo" href="#port">Bỏ qua</a></div>`:!kbL.p?dbVao('Nhập mật khẩu trợ lý để nhận danh mục'):dbNut('noi','Nhận danh mục','pri dbw')}${dbTB()}<small class="mut" id="dbn3">Nếu hai máy có danh mục khác nhau, bạn sẽ được chọn bản muốn giữ.</small></div></section>`}
function dbVe(manh){const e=$('#dbt');if(!e||location.hash=='#dongbo')return;if(!manh&&(e.contains(document.activeElement)&&document.activeElement.matches('input')||$('#dbk')?.value||$('#dbcach')?.open||dbXem||dbXung&&$('.dbc')))return;e.innerHTML=dbThan()}
app.addEventListener('submit',async e=>{const f=e.target;if(f.id=='dbd'){e.preventDefault();const v=$('#dbm').value.trim(),m=v.match(/dongbo-([\w-]{43})(?![\w-])/)||v.match(/^([\w-]{43})$/);dbLoi='';return dbTrang(m?m[1]:'x')}
 if(f.id!='dbf')return;e.preventDefault();const b=$('button',f),v=$('#dbk').value;b.disabled=true;dbLoi='';
 try{delete kbL.p;const r=await kbGoi('/vao',{matkhau:v});kbL.p=r.phien;put('tl',kbL);kbD=null;kbVe();if(location.hash=='#dongbo'){await dbNoi(dbMoi);location.hash='port'}else if(dbS()){dbVe(1);dbKhop()}else{dbXem='';await dbBat();dbVe(1)}}
 catch(x){dbLoi=x.message;if(location.hash=='#dongbo')dbTrang();else dbVe(1)}});
app.addEventListener('click',async e=>{const b=e.target.closest('[data-db]');if(!b||b.disabled)return;const k=b.dataset.db,S=dbS();b.disabled=true;dbLoi='';
 try{if(k=='bat'||k=='batlai'){if(k=='batlai'&&!confirm(khEN('Bật lại từ máy này? Các máy đã nối trước đó phải quét mã mới. Danh mục trên các máy đó vẫn còn.','Restart sync from this device? Devices linked before must scan the new code. Their portfolios stay on them.')))return;if(!kbL.p)dbXem='vao';else await dbBat(k=='batlai')}
  else if(k=='noi'){await dbNoi(dbMoi);location.hash='port';return}
  else if(k=='them')dbXem='qr';else if(k=='hoitat')dbXem='tat';else if(k=='xong')dbXem='';
  else if(k=='chep'){const u=dbUrl(S.k),i=$('#dbl');try{await navigator.clipboard.writeText(u);$('#dbok').textContent=khEN('Đã chép.','Copied.')}catch{i.hidden=false;i.value=u;i.select()}return}
  else if(k=='giu'){const g=$('[name=dbg]:checked')?.value;if(g)dbChon(g);return}
  else if(k=='tatca'){await kbGoi('/dongbo/xoa',{ma:S.ma});dbRoi(S.ma);return}
  else if(k=='tat1'){dbRoi(S.ma);if(kbL.p){const may={...S.may};delete may[S.id];const L=dbNay(),m=dbMoc(L);if(DBK.every(k=>m[k]==S.moc?.[k]))kbGoi('/dongbo',{ma:S.ma,ban:S.ban,goi:await dbGoi(S,{v:1,x:L,may})}).catch(()=>{})}return}
 }catch(x){dbLoi=x.message;if(location.hash=='#dongbo'){dbTrang();return}}finally{b.disabled=false}
 dbVe(1);if($('#dbk'))$('#dbk').focus({preventScroll:true})});
addEventListener('hashchange',()=>{dbXem='';dbLoi=''});
/* Khớp khi mở web, khi quay lại, khi có mạng và mỗi phút lúc đang xem */
document.addEventListener('visibilitychange',()=>{if(!document.hidden)dbKhop();else if(dbHen){clearTimeout(dbHen);dbHen=0;dbKhop()}});addEventListener('online',()=>dbKhop());setInterval(()=>{if(!document.hidden)dbKhop()},6e4);setTimeout(dbKhop,1500);
/* Tab khác cùng máy vừa ghi: nạp lại, để tab này không ghi đè bản cũ */
addEventListener('storage',e=>{const k=e.key?.slice(6);if(KHC||!e.key?.startsWith('radar.')||!DBK.includes(k))return;const x=dbNay();if(k=='port')PF=x.port;else if(k=='me')ME=x.me;else if(k=='locs')LSV=x.locs;else{watch.clear();x.watch.forEach(i=>watch.add(i));side()}TSB=0});
document.head.append(Object.assign(document.createElement('style'),{textContent:`
#dbt{display:grid;gap:16px}#dbt>*{margin:0}#dbt .hd{display:flex;align-items:center;justify-content:space-between}#dbt h2{margin:0}#dbt [hidden]{display:none}
.dbp{display:grid;grid-template-columns:92px 1fr auto 1fr 92px;align-items:center;background:var(--hi);border-radius:22px;padding:22px 10px 16px;max-width:560px;width:100%;box-sizing:border-box;justify-self:center}.dbp span{display:grid;justify-items:center;gap:8px;text-align:center;align-self:start}.dbp svg{height:62px;max-width:100%}.dbp small{white-space:nowrap;color:var(--mut)}.dbp em{font-style:normal;white-space:nowrap;font-size:12px;line-height:1.3;color:var(--ink);min-height:16px}.dbp .dbl svg{height:50px}.dbp i{height:0;border-top:2px dashed var(--mut);opacity:.6;align-self:start;margin-top:32px}.dbp.on i{border-top:2px solid #f79a35;opacity:1}
#dbt .dbw{width:100%;min-height:50px;max-width:560px;justify-self:center}.dbk{display:inline-flex;gap:8px;align-items:center;color:var(--upt);font-size:14px}.dbk i{width:8px;height:8px;border-radius:50%;background:currentColor}.dbz{color:var(--mut)}
#dbt form{display:grid;gap:8px;max-width:560px;width:100%;justify-self:center}#dbt form input{flex:1 1 180px;min-width:0;min-height:46px}#dbl{width:100%}
.dbqr{display:grid;gap:18px;justify-items:center}.dbq{background:#fff;border-radius:22px;padding:12px;box-shadow:0 8px 24px #0005}.dbq svg{width:210px;height:210px;display:block}.dbqt{display:grid;gap:12px;max-width:400px}.dbqt p{margin:0}.dbqt b{font-size:18px;font-weight:500}
.dbc{display:grid;grid-template-columns:1fr 1fr;gap:12px;max-width:560px;width:100%;justify-self:center}.dbc label{position:relative;display:grid;justify-items:center;align-content:start;gap:6px;text-align:center;padding:18px 10px;border-radius:22px;background:var(--hi);border:2px solid transparent;cursor:pointer}.dbc label:has(:checked){border-color:var(--ink)}.dbc label:has(:focus-visible){outline:2px solid var(--ink);outline-offset:3px}.dbc input{position:absolute;opacity:0}.dbc svg{height:62px}.dbc b{font-weight:500}.dbc strong{font-size:22px;font-weight:500}.dbn{font-size:14px}
@media(max-width:700px){#dbt form .pri{width:100%;min-height:50px}}
@media(min-width:900px){.dbqr{grid-template-columns:auto 1fr;align-items:center;justify-items:start;gap:28px}}`}));
