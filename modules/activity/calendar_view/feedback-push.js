'use strict';
const setup=new URLSearchParams(location.hash.slice(1));
history.replaceState(null,'',location.pathname);
const statusText=document.getElementById('status'),enable=document.getElementById('enable'),disable=document.getElementById('disable');
const supported=window.isSecureContext&&'serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
if(!supported){statusText.textContent='이 브라우저에서는 푸시를 사용할 수 없습니다.';enable.disabled=disable.disabled=true;}
else if(!setup.get('ticket')){statusText.textContent='캘린더의 받은 피드백에서 휴대폰 푸시 설정을 다시 열어 주세요.';enable.disabled=true;}
const register=()=>navigator.serviceWorker.register('feedback-worker.js',{scope:'./feedback-push.html'});
enable.onclick=async()=>{
 enable.disabled=true;
 try{
  if(await Notification.requestPermission()!=='granted')throw Error('휴대폰의 브라우저 알림 권한을 허용해 주세요.');
  const registration=await register();
  await navigator.serviceWorker.ready;
  const key=setup.get('key').replaceAll('-','+').replaceAll('_','/');
  const subscription=await registration.pushManager.getSubscription()||await registration.pushManager.subscribe({
   userVisibleOnly:true,applicationServerKey:Uint8Array.from(atob(key),v=>v.charCodeAt(0))});
  const response=await fetch('https://zaynrfzzrtuiherbhoee.supabase.co/rest/v1/rpc/feedback_push_register',{
   method:'POST',headers:{apikey:setup.get('api'),'Content-Type':'application/json'},body:JSON.stringify({p_ticket:setup.get('ticket'),p_endpoint:subscription.endpoint})});
  if(!response.ok||await response.json()!==true)throw Error('연결 시간이 지났거나 연결할 수 없습니다. 캘린더에서 설정을 다시 열어 주세요.');
  statusText.textContent='이 휴대폰의 피드백 푸시가 연결되었습니다.';
 }catch(error){statusText.textContent=error.message;enable.disabled=false;}
};
disable.onclick=async()=>{
 try{
  const registration=await navigator.serviceWorker.getRegistration(location.href);
  const subscription=await registration?.pushManager.getSubscription();
  if(subscription&&!await subscription.unsubscribe())throw Error();
  statusText.textContent='이 기기의 피드백 푸시를 껐습니다.';
 }catch{statusText.textContent='알림 설정을 변경하지 못했습니다. 다시 시도해 주세요.';}
};
