"""Touch/viewport simulation, not a physical-phone or OS keyboard test."""
from pathlib import Path
import socket,subprocess,sys,time,os
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[2]
server=subprocess.Popen([sys.executable,'-m','streamlit','run',str(ROOT/'tests/activity_ui/mobile_harness.py'),'--server.headless=true','--server.port=8504','--server.address=127.0.0.1','--browser.gatherUsageStats=false'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
 for _ in range(100):
  try:
   with socket.create_connection(('127.0.0.1',8504),timeout=.2):break
  except OSError:time.sleep(.2)
 with sync_playwright() as p:
  engine=os.environ.get('HW_TEST_BROWSER','chromium')
  b=getattr(p,engine).launch(headless=True,args=['--no-sandbox'] if engine=='chromium' else [])
  for ua,touch,width,mobile in [('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile',True,390,True),('Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/140 Mobile Safari/537.36',True,412,True),('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15) AppleWebKit/605.1.15',True,1024,True),('Mozilla/5.0 (Windows NT 10.0; Win64; x64)',False,1440,False)]:
   c=b.new_context(viewport={'width':width,'height':900},user_agent=ua,has_touch=touch)
   if touch:c.add_init_script("Object.defineProperty(navigator,'maxTouchPoints',{get:()=>5})")
   page=c.new_page()
   page.route('https://api.github.com/repos/poqter/test/releases/tags/*', lambda route: route.fulfill(json={'assets':[{'browser_download_url':'https://github.com/poqter/test/releases/download/'+route.request.url.rsplit('/',1)[1]+'/hwarang-month-widget.apk'}]}))
   page.goto('http://127.0.0.1:8504');cal=page.frame_locator('iframe[title="modules.activity.center.sales_calendar_view"]')
   notice=cal.get_by_role('dialog').filter(has_text='새 위젯 설치하기')
   if 'Android' not in ua:
    notice.get_by_role('checkbox',name='이번 버전 공지 다시 보지 않기').check()
   notice.get_by_role('button',name='닫기',exact=True).click()
   if 'Android' in ua:
    page.reload()
    expect(notice).to_be_visible()
    notice.get_by_role('checkbox',name='이번 버전 공지 다시 보지 않기').check()
    notice.get_by_role('button',name='닫기',exact=True).click()
    page.reload()
    expect(cal.get_by_role('button',name='월간',exact=True)).to_be_visible()
    assert cal.locator('body').evaluate("() => localStorage.getItem('hwarang-widget-notice-reinstall-widget-v0.2.14')")=='1'
    expect(notice).to_have_count(0)
   expect(cal.get_by_role('button',name='월간',exact=True)).to_have_attribute('aria-pressed','true')
   page.evaluate("""() => {const badge=document.createElement('a');badge.className='_viewerBadge_probe';badge.textContent='Streamlit';badge.href='https://streamlit.io/cloud';document.body.append(badge);const avatar=document.createElement('div');avatar.className='_profilePreview_probe';avatar.innerHTML='<a><img data-testid="appCreatorAvatar"></a>';document.body.append(avatar)}""")
   expect(page.locator('._viewerBadge_probe')).to_be_hidden()
   expect(page.locator('._profilePreview_probe')).to_be_hidden()
   expect(page.get_by_test_id('stApp')).to_have_attribute('data-test-script-state','notRunning')
   frame=page.locator('iframe[title="modules.activity.center.sales_calendar_view"]').element_handle().content_frame()
   frame.wait_for_function('calendarLayoutReady && !calendarLoading')
   header=page.locator('.st-key-mobile_header').bounding_box()
   title_box=page.get_by_role('heading',name='화랑 캘린더',exact=True).bounding_box()
   assert header and title_box
   title_center=title_box['x']+title_box['width']/2
   assert abs(title_center-(header['x']+header['width']/2))<=2
   if width <= 700: assert abs(title_center-width/2)<=2
   day=cal.get_by_role('button',name='2026-11-06 일정 보기',exact=True)
   activate=lambda target:target.tap() if touch else target.click()
   activate(day);expect(cal.locator('dialog[open]')).to_have_count(0)
   frame.wait_for_function('Date.now()-lastTap >= 400')
   activate(day)
   editor=cal.locator('dialog.calendar-panel[open]')
   expect(editor).to_be_visible()
   expect(editor.get_by_label('날짜',exact=True)).to_have_value('2026-11-06')
   title=editor.get_by_label('일정명',exact=True)
   title.fill('회전 후에도 보존')
   # Rotate and reduce the available viewport; no claim about a native keyboard.
   if touch:
    for w,h in [(900,width),(width,420),(width,900)]:
     page.set_viewport_size({'width':w,'height':h})
     expect(title).to_have_value('회전 후에도 보존')
     assert frame.evaluate('document.documentElement.scrollWidth <= innerWidth')
   activate(editor.get_by_role('button',name='팝업 닫기',exact=True))
   expect(cal.get_by_role('button',name='계속 작성',exact=True)).to_be_visible()
   activate(cal.get_by_role('button',name='내용 유지하고 닫기',exact=True))
   expect(cal.locator('dialog[open]')).to_have_count(0)
   frame.wait_for_function('Date.now()-lastTap >= 400')
   activate(day);expect(title).to_have_value('회전 후에도 보존')
   activate(editor.get_by_role('button',name='팝업 닫기',exact=True))
   activate(cal.get_by_role('button',name='저장하지 않고 닫기',exact=True))
   expect(cal.locator('dialog[open]')).to_have_count(0)
   cal.locator('.view-settings > summary').click();cal.get_by_label('주말 표시',exact=True).uncheck();expect(cal.locator('.view-settings')).to_have_attribute('open','')
   page.reload()
   expect(cal.get_by_role('button',name='월간',exact=True)).to_be_visible()
   expect(notice).to_have_count(0)
   expect(cal.get_by_role('button',name='월간',exact=True)).to_have_attribute('aria-pressed','true');cal.locator('.view-settings > summary').click();expect(cal.get_by_label('주말 표시',exact=True)).not_to_be_checked()
   c.close()
  b.close()
 print('PASS simulated phone/tablet/desktop touch, rotation, constrained viewport, draft/reopen and preferences')
finally:
 server.terminate();server.wait(timeout=10)
