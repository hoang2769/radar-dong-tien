// Lệnh của tôi: tính số tiền nên vào, theo dõi lệnh thật, tự chấm kết quả. Lưu trên máy này; đồng bộ nằm ở dongbo.js.
let ME=mem('me',{cap:1000,risk:1,pos:[],done:[]}),DR=null;
const mavg=a=>a.reduce((x,y)=>x+y,0)/a.length;
const saveMe=()=>put('me',ME),mnum=s=>{let x=String(s??'').trim().replace(/[\s$]/g,'');x=x.includes(',')?x.includes('.')?x.lastIndexOf(',')>x.lastIndexOf('.')?x.replace(/\./g,'').replace(',','.'):x.replace(/,/g,''):x.replace(',','.'):x;x=+x;return isFinite(x)&&x>0?x:null},
 /* Ô tiền: 10.000 hay 10,000 đều là mười nghìn */
 mcash=s=>{const x=String(s??'').trim().replace(/[\s$]/g,'');return/^[1-9]\d{0,2}([.,]\d{3})+$/.test(x)?+x.replace(/[.,]/g,''):mnum(s)},raw=x=>x==null?'':String(+x.toPrecision(5)),
 tkS=s=>{s=String(s||'').trim().toUpperCase();return s?D.tokens.filter(t=>t.s.toUpperCase()==s).sort((a,b)=>b.mc-a.mc)[0]:null};
/* Lãi lỗ của một lệnh, tính bằng USD, phần trăm và số lần số tiền chấp nhận mất (R) */
const mpl=(p,x)=>{const k=(x/p.e-1)*p.d,r=Math.abs(p.e-p.sl0)/p.e;return{u:p.n*k,k:k*100,R:r?k/r:null}};
/* Biên dao động ngày: trung bình mức đổi giá đóng cửa 20 ngày, nhân 1,5 để gần với cả râu nến */
const swing20=c=>{const a=c.filter(Boolean).slice(-21),q=a.slice(1).map((x,i)=>Math.abs(x/a[i]-1));return q.length>9?mavg(q)*1.5:null};
function plan(){const t=tkS(DR.s),e=mnum(DR.e),sl=mnum(DR.sl),d=+DR.d,L=d&&DR.fx?Math.max(1,mnum(DR.lev)||1):1;if(!t||!e||!sl)return{t};
 const g=(e-sl)*d/e;if(g<=0)return{t,err:d>0?'Cắt lỗ phải thấp hơn giá vào.':'Cắt lỗ phải cao hơn giá vào.'};
 const lose=ME.cap*ME.risk/100,held=sum1(ME.pos.filter(p=>!p.lev).map(p=>p.n)),room=DR.fx?ME.cap*3:Math.max(0,ME.cap-held),n=Math.min(lose/g,room),liq=DR.fx?e*(1-d*(1/L-.01)):null;
 return{t,e,sl,d,L,g,n,lose:n*g,cut:lose/g>room*1.001,room,liq,tp:e*(1+2*g*d),bad:liq!=null&&(d>0?liq>=sl:liq<=sl)}}
function warns(r){const t=r.t,v=vk1(t)||{},W=[],u=unext(t).filter(x=>x.left<=14&&x.pc>=1)[0],f=perp(t.id)?.f,add=(k,x)=>W.push([k,x]),up=(r.d??+DR.d)>0;
 if(up&&v.du)add(-1,`Đã tăng gấp ${nf(v.du)} lần trong 3 ngày. Trước đây chỉ 16% số lần còn lời sau 30 ngày`);
 if(up&&v.bc?.[0]=='xa')add(-1,`Bảng bằng chứng nghiêng về xả: ${v.bc[2]} trên ${v.bc[3]} mục`);
 if(up&&v.ps?.new_lo)add(-1,'Giá vẫn đang tạo đáy mới');
 if(up&&u)add(-1,`Dự kiến mở khóa ${nf(u.pc)}% lượng lưu hành, ${uleft(u.left)}`);
 if(up&&v.bp)add(1,buE(v));if(up&&v.bc?.[0]=='gom')add(1,`Bảng bằng chứng nghiêng về gom: ${v.bc[1]} trên ${v.bc[3]} mục`);
 if(r.g>.25)add(-1,`Cắt lỗ cách tới ${nf(r.g*100,0)}%, nên số tiền vào phải nhỏ`);
 if(r.g&&r.g<.02)add(-1,'Cắt lỗ quá sát, dễ bị quét chỉ vì dao động thường ngày');
 if(r.n&&t.vol&&r.n>t.vol*.001)add(-1,'Lệnh lớn hơn 0,1% khối lượng ngày, dễ bị trượt giá');
 if(DR.fx&&f!=null&&f*(up?1:-1)>.02)add(-1,`Bạn đang phải trả phí funding ${pc(Math.abs(f),3)} mỗi kỳ, 4 hoặc 8 giờ một kỳ`);
 if(r.bad)add(-1,'Sàn sẽ thanh lý trước khi chạm cắt lỗ. Hãy giảm đòn bẩy');
 if(r.cut)add(0,DR.fx?'Đã giới hạn ở 3 lần vốn':'Đã giới hạn ở số tiền mặt còn lại');
 if(DR.sl&&DR.sl===weakAt(t))add(0,'Cắt lỗ đang đặt đúng mức "Yếu đi khi thủng" của coin này');
 return W}
function planBox(){const r=plan(),b=$('#mplan');if(!b)return;$('#msave').disabled=!r.n;
 if(!r.t){b.innerHTML='<p class="mut">Chọn một coin để bắt đầu.</p>';return}
 b.innerHTML=(r.err?`<p class="dn">${r.err}</p>`:r.n?`<div class="g4">${tl('Nên vào',usd(r.n),r.L>1?`ký quỹ ${usd(r.n/r.L)} với x${nf(r.L,0)}`:`${nf(r.n/r.e,r.n/r.e<10?4:1)} ${esc(r.t.s)}`)}${tl('Nếu chạm cắt lỗ',`<span class="dn">−${usd(r.lose)}</span>`,`${nf(r.lose/ME.cap*100)}% vốn, giá đi ${nf(r.g*100)}%`)}${tl('Lời gấp 2 lần rủi ro',price(r.tp),'có thể chốt nửa ở đây')}${r.liq?tl('Bị thanh lý quanh',price(r.liq),'ước tính'):tl('Phần vốn dùng',nf(r.n/ME.cap*100,0)+'%','của tổng vốn')}</div>`:r.e&&r.sl?'<p class="dn">Đã dùng hết vốn cho các lệnh đang mở.</p>':'')+(W=>W.length?`<ul class="ck">${W.map(([k,x])=>`<li>${k>0?'<i class="g">✓</i>':k<0?'<i class="b">✕</i>':'<i>–</i>'}<span>${esc(x)}</span></li>`).join('')}</ul>`:'')(warns(r))}
/* Mua mà coin có mức "Yếu đi khi thủng" thì cắt lỗ đúng ở mức đó, để hai trang nói cùng một số */
const weakAt=t=>{const l=vk1(t)?.ps?.lo;return+DR.d>0&&l&&l<t.p?raw(l):null};
async function suggest(){const t=tkS(DR.s);if(!t)return;DR.e=raw(t.p);const k=weakAt(t);let c;if(!k)try{c=(await allSeries())[t.id]?.c}catch{}const w=c&&swing20(c);DR.sl=k?k:w?raw(t.p*(1-Math.min(.35,Math.max(.04,3*w))*DR.d)):'';if($('#msl')){$('#men').value=DR.e;$('#msl').value=DR.sl;planBox()}}
/* Việc nên làm với một lệnh đang giữ */
function advice(p,t){const m=mpl(p,t.p),v=vk1(t)||{},o=[];
 if((t.p-p.sl)*p.d<=0)o.push([-1,'Đã thủng cắt lỗ, nên đóng']);
 else if(m.R>=2&&!p.half)o.push([1,'Lời gấp 2 lần rủi ro: có thể chốt nửa và dời cắt lỗ về giá vào']);
 if(p.d>0&&v.bc?.[0]=='xa')o.push([-1,'Nghiêng về xả']);if(p.d>0&&v.du)o.push([-1,'Tăng quá nhanh, nên chốt bớt']);
 const u=unext(t).find(x=>x.left<=7&&x.pc>=1);if(p.d>0&&u)o.push([-1,`Mở khóa ${nf(u.pc)}%, ${uleft(u.left)}`]);
 return o}
/* Tin dán cho bot Telegram: máy chủ đọc và canh giúp mỗi 30 phút */
const botMsg=()=>['/lenh',...ME.pos.map(p=>`${p.s} ${p.d>0?'mua':'short'} ${raw(p.e)} cat ${raw(p.sl)}`),...(watch.size?['theo '+[...watch].map(TK).filter(Boolean).map(t=>t.s).join(' ')]:[])].join('\n');
const anU=x=>AN?'••••':usd(x),anS=x=>AN?'••••':sg(x);
function mine(){if(khDong())return khMo();head('Lệnh của tôi','Vào bao nhiêu, thoát ở đâu, đang lời hay lỗ');DR??={s:'',d:1,fx:0,e:'',sl:'',lev:3};
 const L=ME.pos.map(p=>({p,t:TK(p.id)})).filter(x=>x.t),open=sum1(L.map(x=>mpl(x.p,x.t.p).u)),risk=sum1(L.map(({p})=>Math.max(0,(p.e-p.sl)*p.d/p.e*p.n))),X=ME.done,R=X.map(x=>x.R).filter(x=>x!=null),win=X.filter(x=>x.u>0).length,k=risk/ME.cap*100;
 const inp=(id,l,v,x='')=>`<label class="fi"><small class="mut">${l}</small><input id="${id}" value="${esc(v)}" autocomplete="off" ${x}></label>`,N='inputmode="decimal"';
 app.innerHTML=`${khBar()}${L.length||X.length?`<div class="g4">${tl('Đang lời lỗ',anS(open),L.length+' lệnh đang mở')}${tl('Nếu mọi lệnh chạm cắt lỗ',`<span class="${k>6?'dn':''}">−${anU(risk)}</span>`,nf(k)+'% vốn'+(k>6?', quá nhiều':''))}${tl('Đã chốt',anS(sum1(X.map(x=>x.u))),X.length+' lệnh')}${tl('Mỗi lệnh trung bình',R.length?`${mavg(R)>0?'+':''}${nf(mavg(R),2)}R`:'–',X.length?`thắng ${nf(win/X.length*100,0)}%`:'chưa có lệnh đóng')}</div>`:''}
 <section class="card"><h2>Tính lệnh mới</h2><div class="fg">${inp('mcap','Tổng vốn, USD',raw(ME.cap),N+(AN?' class="anx"':''))}${inp('mrisk','Chịu mất mỗi lệnh, % vốn',raw(ME.risk),N)}</div>
 <div class="ctl">${seg('mkind',[['1','Mua spot'],['L','Long'],['S','Short']],DR.fx?DR.d>0?'L':'S':'1','Loại lệnh')}</div>
 <div class="fg">${inp('mtk','Coin, ví dụ NEAR',DR.s,'list="mtl" autocapitalize="characters"')}${inp('men','Giá vào',DR.e,N)}${inp('msl','Cắt lỗ (gợi ý sẵn, sửa được)',DR.sl,N)}${DR.fx?inp('mlev','Đòn bẩy',raw(DR.lev),N):''}</div><datalist id="mtl">${D.tokens.slice(0,410).map(t=>`<option value="${esc(t.s)}">${esc(t.name)}</option>`).join('')}</datalist>
 <div id="mplan"></div><div class="ctl"><button id="msave" class="pri" disabled>Lưu lệnh này</button><small class="mut">Trang không đặt lệnh thay bạn. Hãy đặt cắt lỗ thật trên sàn.</small></div></section>
 <section class="card"><h2>Đang giữ</h2>${L.length?`<div class="mp">${L.map(({p,t})=>{const m=mpl(p,t.p);return`<div class="mpi"><a class="ctl" href="#token-${t.id}">${logo(t)}<b>${esc(t.s)}</b><span class="mut">${p.lev?`${p.d>0?'Long':'Short'} x${nf(p.lev,0)}`:'Spot'}</span></a><b class="num ${m.u>0?'up':m.u<0?'dn':''}">${AN?'':m.u>0?'+':''}${anU(m.u)} <small>${pc(m.k)}${m.R==null?'':` · ${nf(m.R,1)}R`}</small></b><small class="mut num">Vào ${price(p.e)} · nay <span data-lp="${t.id}">${price(t.p)}</span> · cắt lỗ ${price(p.sl)} · ${anU(p.n)}</small><div class="ps">${evs(advice(p,t))}</div><div class="ctl mb"><button data-mx="close" data-i="${p.i}">Đóng</button>${p.half?'':`<button data-mx="half" data-i="${p.i}">Chốt nửa</button>`}<button data-mx="sl" data-i="${p.i}">Sửa cắt lỗ</button><button data-mx="del" data-i="${p.i}">Xóa</button></div></div>`}).join('')}</div>`:'<p class="mut">Chưa có lệnh nào. Tính một lệnh ở trên rồi bấm Lưu.</p>'}</section>
 <section class="card"><h2>Nhờ Telegram canh giúp</h2><p>Chép tin này rồi gửi cho bot của bạn. Bot kiểm tra mỗi 30 phút, báo khi thủng cắt lỗ, khi lời gấp 2 lần rủi ro, hoặc khi coin bị nạp mạnh lên sàn. Đổi lệnh thì gửi lại.</p><pre class="bm" id="mbm">${esc(botMsg())}</pre><div class="ctl"><button id="mcopy">Chép tin</button><span class="mut" id="mcok" role="status"></span></div></section>
 ${X.length?`<section class="card"><h2>Đã đóng</h2>${TB(['<Token','<Loại','Ngày đóng','Giá vào','Giá ra','Lãi lỗ','R'],[...X].reverse().map(x=>`<tr><td class="name"><b>${esc(x.s)}</b></td><td class="name">${x.lev?x.d>0?'Long':'Short':'Spot'}${x.part?' (nửa)':''}</td><td>${day(x.t1,1)}</td><td>${price(x.e)}</td><td>${price(x.x)}</td><td>${anS(x.u)}</td><td>${x.R==null?'–':nf(x.R,2)}</td></tr>`),'',15)}<p class="mut">${X.length<20?`Cần khoảng 20 lệnh mới biết cách đánh của bạn có lãi thật không. Còn ${20-X.length} lệnh.`:mavg(R)>0?'Từ 20 lệnh trở lên và trung bình dương: cách đánh của bạn đang có hiệu quả.':'Từ 20 lệnh trở lên mà trung bình âm: nên giảm số tiền và xem lại cách vào lệnh.'}</p></section>`:''}
 <details class="how"><summary>Sao lưu và cách đọc</summary><div><p>Lệnh nằm trên máy này. Bật đồng bộ thì chỉ gửi đi bản đã mã hóa. iPhone có thể tự xóa nếu lâu không mở trang, nên hãy sao lưu.</p><div class="ctl"><button id="mexp">Chép bản sao lưu</button><button id="mimp">Khôi phục từ bản sao lưu</button></div><p><b>R</b> là số tiền bạn chấp nhận mất ở lệnh đó. +2R là lời gấp đôi số đó. Thắng 40% số lệnh mà mỗi lần thắng được 2R thì vẫn có lãi.</p><p><b>Cắt lỗ gợi ý</b> khi mua là đáy 30 ngày, đúng mức "Yếu đi khi thủng" ở trang của coin. Lệnh short, hoặc giá đã thủng mức đó, thì cách giá vào 3 lần biên dao động ngày của chính coin đó, trong khoảng 4% tới 35%. <b>Số tiền nên vào</b> tính ngược từ cắt lỗ, để thua một lệnh chỉ mất đúng phần bạn chọn. Phí sàn và trượt giá chưa tính.</p><p><b>Chốt nửa hay giữ trọn?</b> Thử trên khoảng 2.000 lệnh altcoin, hai cách cho kết quả gần như nhau. Chốt nửa chỉ giúp bạn đỡ căng thẳng hơn. Quan trọng nhất là luôn cắt lỗ và không để một lệnh làm mất quá 1–2% vốn.</p></div></details>`;
 planBox();const say=x=>{$('#mcok').textContent=x},copy=async(x,ok)=>{try{await navigator.clipboard.writeText(x);say(ok)}catch{const r=document.createRange();r.selectNodeContents($('#mbm'));getSelection().removeAllRanges();getSelection().addRange(r);say('Trình duyệt không cho chép tự động. Hãy giữ vào khung trên để chép.')}};
 $('#mcap').onchange=e=>{ME.cap=mcash(e.target.value)||ME.cap;saveMe();keep(mine)};$('#mrisk').onchange=e=>{ME.risk=Math.min(10,mnum(e.target.value)||1);saveMe();keep(mine)};
 $('#mtk').onchange=e=>{DR.s=e.target.value.trim().toUpperCase();DR.e=DR.sl='';$('#men').value=$('#msl').value='';planBox();suggest()};
 $('#men').oninput=e=>{DR.e=e.target.value;planBox()};$('#msl').oninput=e=>{DR.sl=e.target.value;planBox()};if($('#mlev'))$('#mlev').oninput=e=>{DR.lev=e.target.value;planBox()};
 app.querySelectorAll('[data-seg="mkind"]').forEach(b=>b.onclick=()=>{const v=b.dataset.v;DR.fx=+(v!='1');DR.d=v=='S'?-1:1;keep(mine);suggest()});
 $('#msave').onclick=()=>{const r=plan();if(!r.n)return;ME.pos.push({i:Date.now(),id:r.t.id,s:r.t.s,d:r.d,e:r.e,sl:r.sl,sl0:r.sl,n:r.n,lev:DR.fx?r.L:0,t:Date.now()});saveMe();DR=null;keep(mine)};
 app.querySelectorAll('[data-mx]').forEach(b=>b.onclick=()=>{const p=ME.pos.find(x=>x.i==b.dataset.i),a=b.dataset.mx,t=TK(p.id);if(!p)return;
  if(a=='del'){if(!confirm(`Xóa lệnh ${p.s}? Lệnh sẽ không được tính vào kết quả.`))return;ME.pos=ME.pos.filter(x=>x!=p)}
  else if(a=='sl'){const x=mnum(prompt(`Cắt lỗ mới của ${p.s}`,raw(p.sl)));if(!x)return;p.sl=x}
  else{const x=mnum(prompt(a=='half'?`Đã chốt một nửa ${p.s} ở giá nào?`:`Đã đóng ${p.s} ở giá nào?`,raw(t.p)));if(!x)return;const q=a=='half'?p.n/2:p.n,m=mpl({...p,n:q},x);ME.done.push({...p,n:q,x,t1:Date.now(),u:m.u,R:m.R,part:a=='half'||p.half});if(a=='half'){p.n/=2;p.half=1;p.sl=p.e}else ME.pos=ME.pos.filter(y=>y!=p)}
  saveMe();keep(mine)});
 $('#mcopy').onclick=()=>copy(botMsg(),'Đã chép. Mở Telegram, dán cho bot.');$('#mexp').onclick=()=>copy(JSON.stringify(ME),'Đã chép bản sao lưu. Hãy cất vào ghi chú.');
 $('#mimp').onclick=()=>{const x=prompt('Dán bản sao lưu vào đây');if(!x)return;try{const m=JSON.parse(x);if(!Array.isArray(m.pos)||!Array.isArray(m.done)||!(m.cap>0))throw 0;if((ME.pos.length||ME.done.length)&&!confirm('Thay các lệnh đang có bằng bản sao lưu này?'))return;ME={cap:+m.cap,risk:+m.risk||1,pos:m.pos.filter(p=>p.e>0&&p.sl>0&&p.n>0),done:m.done};saveMe();keep(mine)}catch{alert('Bản sao lưu không đúng.')}}}
/* Thẻ lệnh trên trang Hôm nay */
const mineCard=()=>{if(khDong())return'';const L=ME.pos.map(p=>({p,t:TK(p.id)})).filter(x=>x.t);if(!L.length)return'<p class="rec">Sắp mua coin nào? <a href="#mine">Tính trước nên vào bao nhiêu và cắt lỗ ở đâu</a>.</p>';const A=L.flatMap(x=>advice(x.p,x.t).map(a=>[a[0],x.t.s+': '+a[1]]));return`<a class="card cl" href="#mine"><span class="mut">Lệnh của tôi</span><b>${anS(sum1(L.map(x=>mpl(x.p,x.t.p).u)))}</b><small class="mut">${L.length} lệnh đang mở</small>${A.length?`<span class="ps">${evs(A,4)}</span>`:''}</a>`};
