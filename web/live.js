// Dữ liệu trực tiếp: trình duyệt nối thẳng luồng công khai của Binance, không cần key hay máy chủ.
// Nến ngày cho giá, khối lượng và lượng mua chủ động từ 0 giờ UTC; miniTicker cho mức thay đổi 24 giờ.
const RT={ws:null,on:false,last:0,tries:0,timer:0,by:new Map,dirty:new Set,view:null},WSU='wss://data-stream.binance.vision/stream',KEEP=3e5;
const net5=t=>{const h=t.lh;return h?.length>1&&h.at(-1).at-h[0].at>5e4?h.at(-1).n-h[0].n:null};
const TX={lp:t=>price(t.p),ld:t=>cp(t.d1),la:t=>arrow(t.d1),lv:t=>usd(t.lv),ln:t=>t.ln==null?'–':`<span class="${t.ln>0?'up':'dn'}">${sg(t.ln)}</span>`,l5:t=>{const x=net5(t);return x==null?'–':`<span class="${x>0?'up':x<0?'dn':''}">${sg(x)}</span>`}};
function setPrice(t,p){if(!(p>0))return;t.mc*=p/t.p;if(t.fdv)t.fdv*=p/t.p;t.p=p}
// Chỉ thay chữ ở những ô đang có trên trang
function paint(ts){const by=new Map(ts.map(t=>[t.id,t]));for(const k in TX)for(const e of document.querySelectorAll(`[data-${k}]`)){const t=by.get(e.dataset[k]);if(!t)continue;const h=TX[k](t);if(e._h===h)continue;const up=k=='lp'&&e._p?t.p-e._p:0;e._h=h;e._p=t.p;e.innerHTML=h;if(up){e.classList.remove('fu','fd');void e.offsetWidth;e.classList.add(up>0?'fu':'fd')}}}
function onMsg(m){const d=m.data;if(!d)return;const t=RT.by.get(d.s);if(!t)return;RT.last=liveAt=Date.now();
 if(d.e=='24hrMiniTicker'){setPrice(t,d.c/t.mul);t.d1=(d.c/d.o-1)*100;t.q24=+d.q}
 else if(d.e=='kline'){const k=d.k;setPrice(t,k.c/t.mul);if(t.lday!=k.t){t.lday=k.t;t.lh=[]}t.lv=+k.q;t.ln=2*k.Q-k.q;
  const h=t.lh,n={at:liveAt,n:t.ln};if(h.length>1&&n.at-h.at(-2).at<1e4)h[h.length-1]=n;else h.push(n);while(h.length>2&&n.at-h[1].at>KEEP)h.shift()}
 RT.dirty.add(t)}
function connect(){if(!D||RT.ws||document.hidden)return;clearTimeout(RT.timer);RT.by=new Map(D.tokens.filter(t=>t.pair&&t.mul).map(t=>[t.pair,t]));let w;try{w=new WebSocket(WSU)}catch{return}RT.ws=w;
 w.onopen=()=>{for(const t of RT.by.values())t.lh=[];const top=new Set([...RT.by.values()].sort((a,b)=>b.mc-a.mc).slice(0,200)),s=[...RT.by].flatMap(([p,t])=>[...(top.has(t)?[p.toLowerCase()+'@kline_1d']:[]),p.toLowerCase()+'@miniTicker']);
  for(let i=0;i*100<s.length;i++)setTimeout(()=>{if(RT.ws==w&&w.readyState==1)w.send(JSON.stringify({method:'SUBSCRIBE',params:s.slice(i*100,i*100+100),id:i+1}))},i*350)};
 w.onmessage=e=>{let m;try{m=JSON.parse(e.data)}catch{return}if(m.data){RT.tries=0;RT.on=true;onMsg(m)}};
 w.onclose=()=>{if(RT.ws!=w)return;RT.ws=null;RT.on=false;stamp();if(!document.hidden)RT.timer=setTimeout(connect,Math.min(6e4,2e3*2**RT.tries++))}}
function disconnect(){clearTimeout(RT.timer);const w=RT.ws;RT.ws=null;RT.on=false;w?.close()}
// Nạp lại dữ liệu tạo ra object token mới: nối tiếp số trực tiếp sang object mới
function relink(){for(const t of D.tokens){const o=RT.by.get(t.pair);if(o&&o!=t){for(const k of['lday','lv','ln','lh','q24','h1'])t[k]=o[k];if(RT.on){setPrice(t,o.p);t.d1=o.d1}RT.by.set(t.pair,t)}}}
setInterval(()=>{if(typeof D=='undefined'||!D)return;if(RT.on&&Date.now()-RT.last>3e4){disconnect();connect()}if(RT.dirty.size){paint([...RT.dirty]);RT.dirty.clear();RT.view?.()}stamp()},1000);
// Ẩn tab thì ngắt để đỡ tốn pin và mạng, quay lại thì nối tiếp
document.addEventListener('visibilitychange',()=>{if(document.hidden)disconnect();else if(liveAt)connect()});

/* Trang Trực tiếp */
P.nw='in5';const NS={in5:['Mua ròng 5 phút',net5,-1],out5:['Bán ròng 5 phút',net5,1],inD:['Mua ròng hôm nay',t=>t.ln,-1],outD:['Bán ròng hôm nay',t=>t.ln,1],vol:['Khối lượng',t=>t.lv,-1]};
function realtime(){head('Trực tiếp','Giá và mua bán chủ động đang diễn ra trên Binance');
 app.innerHTML=`<div class="g4" id="rtt"></div><section class="card"><div class="hd"><h2>Đang diễn ra</h2>${pseg('nw',Object.entries(NS).map(([k,v])=>[k,v[0]]),'Sắp xếp')}</div><div id="rtb"></div><small class="mut">Hôm nay tính từ 0 giờ UTC, tức 7 giờ sáng Việt Nam. Mua ròng là lượng mua chủ động trừ bán chủ động ở cặp USDT trên Binance. Thứ tự đổi mỗi 5 giây và đứng yên khi bạn trỏ chuột vào bảng.</small></section>`;
 let at=0;const box=$('#rtb'),tiles=()=>{const T=D.tokens.filter(t=>t.lv!=null),V=T.reduce((a,t)=>a+t.lv,0),N=T.reduce((a,t)=>a+t.ln,0),F=T.map(net5).filter(x=>x!=null),f=F.reduce((a,b)=>a+b,0);
  $('#rtt').innerHTML=tl('Khối lượng hôm nay',T.length?usd(V):'–',T.length+'/'+D.tokens.length+' token đã có số')+tl('Mua ròng hôm nay',T.length?sg(N):'–',V?pc(N/V*100,2)+' khối lượng':'')+tl('Mua ròng 5 phút',F.length?sg(f):'–',F.length?'cộng '+F.length+' token':'đang gom số, chờ khoảng 1 phút')+tl('Token mua ròng hôm nay',T.length?T.filter(t=>t.ln>0).length+'/'+T.length:'–','số token')},
 list=()=>{const[,f,d]=NS[P.nw],v=t=>f(t)??null,L=[...D.tokens].sort((a,b)=>{const x=v(a),y=v(b);return x==null?(y==null?b.mc-a.mc:1):y==null?-1:(x-y)*d})
  const sl=$('.scroll',box)?.scrollLeft||0;box.innerHTML=TB(['<Token','Giá','24 giờ','Ròng 5 phút','Ròng hôm nay','Khối lượng hôm nay'],L.map(t=>row(t,['lp','ld','l5','ln','lv'].map(k=>`<span data-${k}="${t.id}">${TX[k](t)}</span>`))),undefined,40);$('.scroll',box).scrollLeft=sl;at=Date.now()};
 const view=()=>{if(!box.isConnected)return;tiles();if(Date.now()-at>5e3&&!box.matches(':hover')&&(!box.contains(document.activeElement)||document.activeElement.matches('.sh')))list()};tiles();list();RT.view=view;stopFx=()=>{RT.view=null}}
