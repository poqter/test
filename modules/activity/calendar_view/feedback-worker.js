self.addEventListener('install',event=>event.waitUntil(self.skipWaiting()));
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
self.addEventListener('push',event=>{
 event.waitUntil(self.registration.showNotification('화랑 캘린더',{body:'지점장님이 새 피드백을 남겼습니다.'}));
});
self.addEventListener('notificationclick',event=>{
 event.notification.close();
 event.waitUntil(self.clients.openWindow('https://hwarang-calendar.streamlit.app/calendar?view=mobile-calendar&feedback=inbox'));
});
