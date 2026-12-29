"""Verify the real workspace tool wrapper keeps shell state mounted on input."""
from pathlib import Path
import subprocess, sys, tempfile, time, socket
from playwright.sync_api import sync_playwright, expect
root=Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as tmp:
    script=Path(tmp)/'shell.py'
    script.write_text(f'''import sys
sys.path.insert(0,{str(root)!r})
import streamlit as st
import app as workspace
st.set_page_config(initial_sidebar_state="collapsed")
workspace.inject_global_styles()
workspace.apply_workspace_design()
from modules.shared.brand_ui import apply
if st.session_state.get('active_app') == 'analyzer':
 st.markdown('<div class="hw-task-marker"></div>',unsafe_allow_html=True)
else:apply()
from modules.shell.navigation import navigate
st.session_state['ws_allowed_ids']=['analyzer']
def change_view():
 target='home' if st.session_state.get('active_app')=='analyzer' else 'analyzer'
 navigate(target,state=st.session_state)
with st.sidebar:st.button('메뉴 항목')
from modules.shared.brand_ui import identity
identity('WORKSPACE',{{'display_name':'Test'}})
st.button('화면 전환',on_click=change_view)
st.caption('ROUTE='+st.session_state.get('active_app','home'))
st.session_state['shell_runs']=st.session_state.get('shell_runs',0)+1
st.caption('SHELL_RUNS='+str(st.session_state['shell_runs']))
def tool(*args,**kwargs):
    text=st.text_input('도구 입력',key='tool_input')
    st.write('입력값: '+text)
workspace.dispatch=tool
class Auth:
 def refresh(self,state):return state
 def workspace_permission_role(self,profile):return 'user'
workspace.auth_service=lambda:Auth()
st.session_state['hwarang_auth']={{'profile':{{'id':'synthetic','role':'user'}}}}
workspace.render_task_content('synthetic','user',['synthetic'])
''')
    process=subprocess.Popen([sys.executable,'-m','streamlit','run',str(script),'--server.headless=true','--server.port=8505','--server.address=127.0.0.1','--browser.gatherUsageStats=false'],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with socket.create_connection(('127.0.0.1',8505),timeout=.2):break
            except OSError:time.sleep(.2)
        with sync_playwright() as p:
            b=p.chromium.launch(headless=True);page=b.new_page()
            # The isolated temporary entrypoint has no production static route.
            page.route('**/app/static/LINESeedKR-Bd.woff2',lambda route:route.fulfill(path=str(root/'static/LINESeedKR-Bd.woff2'),content_type='font/woff2'))
            page.goto('http://127.0.0.1:8505')
            try:
                expect(page.get_by_text('SHELL_RUNS=1',exact=True)).to_be_visible(timeout=15000)
            except AssertionError:
                print(page.locator('body').inner_text())
                raise
            page.get_by_label('도구 입력').fill('입력 유지');page.get_by_label('도구 입력').press('Tab')
            try:
                expect(page.get_by_text('입력값: 입력 유지',exact=True)).to_be_visible()
            except AssertionError:
                print(page.locator('body').inner_text())
                raise
            expect(page.get_by_text('SHELL_RUNS=1',exact=True)).to_be_visible()
            expect(page.get_by_test_id('stException')).to_have_count(0)
            for width in (1280,390):
                page.set_viewport_size({'width':width,'height':844})
                page.reload()
                expect(page.get_by_test_id('stSidebar')).to_have_attribute('aria-expanded','false')
                expect(page.get_by_test_id('stMainBlockContainer')).to_have_css('padding-top','48px')
                expect(page.locator('.brand-header')).to_be_visible()
                assert page.locator('.brand-header').bounding_box()['y']<=52
                opener=page.get_by_test_id('stExpandSidebarButton')
                expect(opener).to_be_visible();opener.click()
                expect(page.get_by_test_id('stSidebar')).to_have_attribute('aria-expanded','true')
                if width==1280:
                    sidebar=page.get_by_test_id('stSidebar')
                    expect(sidebar).to_have_css('width','260px')
                    page.get_by_role('button',name='화면 전환',exact=True).click()
                    expect(page.get_by_text('ROUTE=analyzer',exact=True)).to_be_visible()
                    expect(sidebar).to_have_css('width','260px')
                    page.get_by_role('button',name='화면 전환',exact=True).click()
                    expect(page.get_by_text('ROUTE=home',exact=True)).to_be_visible()
                    expect(sidebar).to_have_css('width','260px')

                page.get_by_test_id('stSidebarCollapseButton').locator('button').click()
                expect(opener).to_be_visible()

            # Cloud adds a host-level management button and app-level toolbar
            # actions. Local Streamlit has neither, so model both in their
            # real documents and insert them after the workspace has mounted.
            host='http://127.0.0.1:8505/cloud-shell'
            page.route(host,lambda route:route.fulfill(content_type='text/html',body="""
                <style>body{margin:0}iframe{width:100%;height:100vh;border:0}</style>
                <iframe title="streamlitApp" src="/"></iframe>"""))
            for width in (1280,390):
                page.set_viewport_size({'width':width,'height':844})
                page.goto(host)
                app=page.frame_locator('iframe[title="streamlitApp"]')
                expect(app.get_by_text('SHELL_RUNS=1',exact=True)).to_be_visible(timeout=15000)
                page.evaluate("""() => document.body.insertAdjacentHTML('beforeend',
                    '<button data-testid="manage-app-button">Manage app</button>')""")
                app.get_by_test_id('stToolbar').evaluate("""toolbar => {
                    const actions = document.createElement('div');
                    actions.dataset.testid = 'stToolbarActions';
                    actions.id = 'cloud-actions';
                    actions.innerHTML = '<button>Share</button><button aria-label="Star">☆</button>';
                    toolbar.append(actions);
                    document.querySelector('[data-testid="stMain"]').insertAdjacentHTML(
                        'afterbegin', '<button id="workspace-share">Share</button>');
                }""")
                manage=page.get_by_test_id('manage-app-button')
                buttons=app.locator('#cloud-actions button')
                expect(manage).to_have_count(1)
                expect(manage).to_be_hidden()
                expect(buttons).to_have_count(2)
                expect(buttons.first).to_be_hidden()
                expect(buttons.last).to_be_hidden()
                expect(app.locator('#workspace-share')).to_be_visible()
                app.get_by_test_id('stExpandSidebarButton').click(timeout=5000)
                expect(app.get_by_test_id('stSidebar')).to_have_attribute('aria-expanded','true')
                app.get_by_test_id('stSidebarCollapseButton').locator('button').click(timeout=5000)
                expect(app.get_by_test_id('stExpandSidebarButton')).to_be_visible()
            b.close()
    finally:process.terminate();process.wait(timeout=10)
print('PASS common workspace shell stays mounted during tool input')
