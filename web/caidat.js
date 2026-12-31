// App trên điện thoại: đăng ký phần chạy nền, trang hướng dẫn cài, kéo xuống để tải lại, báo khi mất mạng.
if('serviceWorker'in navigator&&location.protocol!='file:')addEventListener('load',()=>navigator.serviceWorker.register('sw.js',{updateViaCache:'none'}).catch(()=>{}));
const laApp=()=>matchMedia('(display-mode:standalone)').matches||navigator.standalone===true,laIOS=/iPhone|iPad|iPod/.test(navigator.userAgent)||navigator.platform=='MacIntel'&&navigator.maxTouchPoints>1;
let caiNgay=null;addEventListener('beforeinstallprompt',e=>{e.preventDefault();caiNgay=e;if(location.hash=='#caidat')keep(caiP)});addEventListener('appinstalled',()=>{caiNgay=null;put('caian',1);if(D)keep(route)});
const buoc=L=>`<ol class="cbs">${L.map(([i,a,b])=>`<li><span class="cbi">${ico(i)}</span><span><b>${a}</b><small class="mut">${b}</small></span></li>`).join('')}</ol>`,
 IC={chia:'<path d="M12 15V4M8 7.500 12 3.500l4 4M7 11H5v9.500h14V11h-2"/>',them:'<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M12 8.500v7M8.500 12h7"/>',ok:'<path d="m5 12.500 4.500 4.500L19 7.500"/>',menu:'<path d="M12 5.500v.01M12 12v.01M12 18.500v.01"/>',web:'<circle cx="12" cy="12" r="8.500"/><path d="M3.500 12h17M12 3.500c5 5 5 12 0 17c-5-5-5-12 0-17"/>'};
function caiP(){head('Cài app','Mở KBA từ màn hình chính như một app');
 const ip=`<section class="card"><h2>iPhone</h2>${buoc([[IC.web,'Mở web này bằng Safari','Không mở từ trong Telegram hay Facebook'],[IC.chia,'Bấm nút Chia sẻ','Không thấy thì bấm nút ba chấm trước'],[IC.them,'Chọn Thêm vào MH chính','Kéo danh sách xuống một chút'],[IC.ok,'Bấm Thêm','Nếu có mục Mở dưới dạng ứng dụng web thì để bật']])}</section>`,
 an=`<section class="card"><h2>Android</h2>${caiNgay?'<button class="pri" id="cnow">Cài ngay</button>':buoc([[IC.web,'Mở web này bằng Chrome','Không mở từ trong Telegram hay Facebook'],[IC.menu,'Bấm nút ba chấm','Góc trên bên phải'],[IC.them,'Chọn Thêm vào màn hình chính','Rồi bấm Cài đặt']])}</section>`;
 app.innerHTML=`${laApp()?'<p class="say"><b class="up">Bạn đang dùng app.</b></p>':''}<div class="g2e">${laIOS||!/Android/.test(navigator.userAgent)?ip+an:an+ip}</div>
 <section class="card"><h2>Mang danh mục vào app</h2><p>Trên iPhone, app và Safari giữ dữ liệu riêng. Bật đồng bộ ở Safari, chép mã, rồi mở app và dán vào đây.</p><div class="ctl">${laApp()?'<a class="mo" href="#dongbo">Dán mã đồng bộ</a>':'<a class="mo" href="#port">Bật đồng bộ</a>'}${laApp()?'':'<button class="pri" id="tcopy">Chép đường dẫn</button>'}<a class="mo" href="#nhan">Dán đường dẫn</a><span class="mut" id="tcok" role="status"></span></div><input id="tlink" readonly hidden aria-label="Đường dẫn"></section>
 ${how('<p>App dùng chung số liệu với web và tự có bản mới, không cần cập nhật. Kéo xuống ở đầu trang để tải lại.</p><p>Khi mất mạng, app vẫn mở được số liệu của lần xem trước và có dòng báo. Giá lúc đó là giá cũ.</p><p>App không gửi thông báo đẩy. Cảnh báo giá và dòng tiền vẫn đến qua Telegram.</p>')}`;
 if($('#cnow'))$('#cnow').onclick=async()=>{const p=caiNgay;caiNgay=null;await p.prompt();keep(caiP)}}
/* Dòng mời cài ở trang chủ, chỉ trên điện thoại và tắt được */
const caiMoi=()=>phone.matches&&!laApp()&&!mem('caian',0)?`<div class="cmoi"><img src="icon-192.png?v=2" alt="" width="40" height="40"><a href="#caidat"><b>Cài app lên điện thoại</b><small class="mut">Mở nhanh, không còn thanh trình duyệt</small></a><button id="cxoa" aria-label="Ẩn">${ico('<path d="m6 6 12 12M18 6 6 18"/>')}</button></div>`:'';
app.addEventListener('click',e=>{if(e.target.closest('#cxoa')){put('caian',1);e.target.closest('.cmoi').remove()}});
/* Mất mạng: nói rõ đang xem số cũ */
const mang=document.createElement('div');mang.id='mang';mang.setAttribute('role','status');mang.hidden=true;document.body.append(mang);
const xemMang=()=>{mang.hidden=navigator.onLine!==false;if(!mang.hidden)mang.innerHTML=`<b>Không có mạng.</b> <span>${D?'Đang xem số liệu cũ':'Chưa có số liệu đã lưu'}</span>`};
addEventListener('offline',xemMang);addEventListener('online',()=>{xemMang();if(!D)location.reload();else visit()});setTimeout(xemMang,1500);
/* App trên iPhone không có nút tải lại, nên kéo xuống ở đầu trang để tải */
if(navigator.standalone===true){const k=document.createElement('div');k.id='keo';k.innerHTML=ico('<path d="M19 12a7 7 0 1 1-2-5M17 3v4h-4"/>');document.body.append(k);let y0=null,x0=0,d=0;
 const xong=()=>{k.classList.remove('dk');k.style.cssText='';y0=null;d=0};
 addEventListener('touchstart',e=>{y0=scrollY<=0&&e.touches.length==1&&!$('#bd')?.open&&!shell.classList.contains('open')&&!e.target.closest('canvas,.scroll,input,select')?e.touches[0].clientY:null;x0=e.touches[0].clientX;d=0},{passive:true});
 addEventListener('touchmove',e=>{if(y0==null)return;d=e.touches[0].clientY-y0;if(d<0||Math.abs(e.touches[0].clientX-x0)>Math.max(24,d))return xong();const v=Math.min(1,d/110);k.classList.add('dk');k.style.cssText=`opacity:${v};transform:translate(-50%,${v*54}px) rotate(${d*2}deg)`},{passive:true});
 addEventListener('touchend',()=>{if(y0==null)return;if(d>=110){k.classList.add('quay');setTimeout(()=>location.reload(),250)}else xong()});addEventListener('touchcancel',xong)}
