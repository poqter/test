'use strict';
const setup=new URLSearchParams(location.hash.slice(1));
history.replaceState(null,'',location.pathname);
const statusText=document.getElementById('status'),enable=document.getElementById('enable'),disable=document.getElementById('disable');
const help=document.getElementById('next-step'),back=document.getElementById('reopen');
const supported=window.isSecureContext&&'serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
const hasSetup=['ticket','key','api'].every(name=>!!setup.get(name));
const permissionHelp='Chrome 메뉴(⋮) → 설정 → 사이트 설정 → 알림에서 화랑 캘린더의 사이트 알림 상태를 확인해 주세요.';
const reopenHelp='캘린더의 받은 피드백 → 휴대폰 푸시 설정에서 새 링크를 열어 주세요.';
function show(code,message,next='',reopen=false){
 statusText.dataset.state=code;statusText.textContent=message;
 help.textContent=next;help.hidden=!next;back.hidden=!reopen;
}
function showBlocked(){
 show('permission-denied','Chrome에서 이 사이트의 알림 권한이 차단되어 있습니다.',
  permissionHelp+' 이 사이트를 허용으로 바꾼 뒤 알림 받기를 눌러 주세요.');
}
function showUnanswered(){
 show('permission-default','Chrome에서 아직 알림 허용 응답을 받지 못했습니다.',
  '주소창 아래에 알림 요청이 표시됐는지 보세요. 요청이 없다면 Chrome 메뉴(⋮) → 설정 → 사이트 설정 → 알림에서 조용한 메시지 사용 여부를 확인해 주세요. 기기는 아직 등록되지 않았습니다.');
}
function bounded(promise,ms){
 let timeout;
 const deadline=new Promise((_,reject)=>{timeout=setTimeout(()=>reject(new Error('timeout')),ms)});
 return Promise.race([promise,deadline]).finally(()=>clearTimeout(timeout));
}
function initial(){
 if(!supported){
  show('unsupported','이 브라우저에서는 웹 푸시를 사용할 수 없습니다.','안드로이드 Chrome 일반 탭에서 캘린더를 직접 열어 주세요.');
  enable.disabled=disable.disabled=true;
 }else if(window.self!==window.top){
  show('embedded','지금은 앱 안의 창에서 푸시 설정을 열었습니다.','Chrome 일반 탭에서 캘린더를 직접 열고 설정을 다시 시작해 주세요.',true);
  enable.disabled=disable.disabled=true;
 }else if(!hasSetup){
  show('link-missing','유효한 푸시 설정 링크가 없습니다.',reopenHelp,true);
  enable.disabled=true;
 }else if(Notification.permission==='denied'){showBlocked();}
}
initial();

enable.onclick=async()=>{
 if(enable.disabled||!supported||!hasSetup||window.self!==window.top)return;
 enable.disabled=disable.disabled=true;
 let stage='permission';
 try{
  // Request permission from the click itself, before any asynchronous setup work.
  const permission=Notification.permission==='default'
   ? await bounded(Notification.requestPermission(),25000) : Notification.permission;
  if(permission==='denied'){showBlocked();return;}
  if(permission!=='granted'){showUnanswered();return;}
  show('connecting','알림이 허용됐습니다. 이 기기를 연결하는 중입니다.');
  stage='browser';
  const registration=await bounded(navigator.serviceWorker.register('feedback-worker.js',{scope:'./feedback-push.html'}),10000);
  await bounded(navigator.serviceWorker.ready,10000);
  const key=setup.get('key').replaceAll('-','+').replaceAll('_','/');
  const subscription=await bounded(registration.pushManager.getSubscription(),10000)||await bounded(registration.pushManager.subscribe({
   userVisibleOnly:true,applicationServerKey:Uint8Array.from(atob(key),v=>v.charCodeAt(0))}),12000);
  stage='network';
  const response=await fetch('https://zaynrfzzrtuiherbhoee.supabase.co/rest/v1/rpc/feedback_push_register',{
   method:'POST',headers:{apikey:setup.get('api'),'Content-Type':'application/json'},body:JSON.stringify({p_ticket:setup.get('ticket'),p_endpoint:subscription.endpoint}),signal:AbortSignal.timeout(10000)});
  if(!response.ok){
   show('server-error','알림은 허용됐지만 서버가 기기 등록 요청을 처리하지 못했습니다.',
    '잠시 후 새 설정 링크로 한 번 확인해 주세요. 같은 메시지가 반복되면 이 화면을 보내 주세요.',true);return;
  }
  if(await response.json()!==true){
   show('registration-rejected','서버가 이 기기의 푸시 등록을 완료하지 못했습니다.',
    '설정 링크가 만료됐거나 이 브라우저의 푸시 연결을 등록할 수 없습니다. '+reopenHelp,true);return;
  }
  show('registered','이 휴대폰의 피드백 푸시가 연결되었습니다.');
 }catch{
  if(stage==='permission'){if(Notification.permission==='denied')showBlocked();else showUnanswered();}
  else if(stage==='browser'){show('subscription-error','알림은 허용됐지만 Chrome이 이 기기의 푸시 연결을 준비하지 못했습니다.',
   'Chrome 일반 탭인지 확인해 주세요. 이미 일반 탭이라면 권한을 다시 바꾸지 말고 이 화면을 보내 주세요.');}
  else{show('network-error','알림은 허용됐지만 기기 등록 응답을 확인하지 못했습니다.',
   '인터넷 연결을 확인한 뒤 새 설정 링크를 열어 주세요. 연결 완료 문구가 나올 때까지 푸시는 미확인 상태입니다.',true);}
 }finally{enable.disabled=disable.disabled=false;}
};

disable.onclick=async()=>{
 if(disable.disabled)return;
 try{
  const registration=await navigator.serviceWorker.getRegistration(location.href);
  const subscription=await registration?.pushManager.getSubscription();
  if(subscription&&!await subscription.unsubscribe())throw Error();
  show('off','이 기기의 피드백 푸시를 껐습니다.');
 }catch{show('disable-error','알림 설정을 변경하지 못했습니다. 다시 시도해 주세요.');}
};
