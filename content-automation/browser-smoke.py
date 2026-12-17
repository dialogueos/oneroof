#!/usr/bin/env python3
"""Loopback Chrome smoke test. No real contact data, submissions or remote navigation."""
import http.server, json, os, pathlib, shutil, subprocess, threading, time, urllib.request
ROOT=pathlib.Path.cwd()
BASELINE=subprocess.check_output(['git','show','38d7a53d80ddfdb694b67483239e4cf3a296fd08:index.html'])
class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path.split('?')[0]=='/__baseline__.html':
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8')
            self.end_headers(); self.wfile.write(BASELINE); return
        super().do_GET()
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
port=server.server_port
driver=shutil.which('chromedriver')
if not driver:
    driver=str(pathlib.Path(os.environ.get('CHROMEWEBDRIVER',''))/'chromedriver')
if not pathlib.Path(driver).is_file():raise RuntimeError('Preinstalled ChromeDriver not found')
proc=subprocess.Popen([driver,'--port=9515','--allowed-ips=127.0.0.1'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def call(method,path,data=None):
    req=urllib.request.Request('http://127.0.0.1:9515'+path, data=json.dumps(data).encode() if data is not None else None,method=method,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=20) as response:return json.load(response)['value']
try:
    for _ in range(50):
        try:call('GET','/status'); break
        except Exception:time.sleep(.2)
    else:raise RuntimeError('ChromeDriver did not start')
    session=call('POST','/session',{'capabilities':{'alwaysMatch':{'browserName':'chrome','goog:chromeOptions':{'args':['--headless=new','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--window-size=1440,900']}}}})
    sid=session['sessionId']; endpoint='/session/'+sid
    def js(script):return call('POST',endpoint+'/execute/sync',{'script':script,'args':[]})
    def nav(path):call('POST',endpoint+'/url',{'url':f'http://127.0.0.1:{port}/'+path})
    try:
        for width in (1440,900,375):
            call('POST',endpoint+'/goog/cdp/execute',{'cmd':'Emulation.setDeviceMetricsOverride','params':{'width':width,'height':900,'deviceScaleFactor':1,'mobile':width<500}})
            nav('__baseline__.html')
            old=js("return {w:innerWidth,scroll:document.documentElement.scrollWidth}")
            nav('index.html')
            new=js("return {w:innerWidth,scroll:document.documentElement.scrollWidth,title:document.title,rail:!!document.querySelector('.office-rail'),forms:document.querySelectorAll('form.review-pane').length}")
            assert new['w']==old['w']==width,(old,new)
            assert new['scroll']<=max(width,old['scroll'])+1,(width,old,new)
            assert 'ONE ROOF' in new['title'] and new['rail'] and new['forms']==2,new
            js("go('blog')")
            assert js("return document.getElementById('page-blog').classList.contains('active') || getComputedStyle(document.getElementById('page-blog')).display !== 'none'")
            assert js("return !!document.querySelector('#page-blog a[href=\"guides/\"]')")
            js("go('review')")
            assert js("return ['roConsent','rpConsent'].every(k=>document.getElementById(k)&&!document.getElementById(k).checked)")
            js("openChat(); chatHuman()")
            assert js("return !document.getElementById('chatOverlay').classList.contains('hidden') && document.getElementById('chatOverlay').innerText.includes('Prepare an email request')"),'Guide did not show genuine contact options'
            js("chatQuick('__reply__')")
            assert js("return document.getElementById('chatOverlay').classList.contains('hidden') && !document.getElementById('roConsent').checked")
            js("openChat(); handleChatInput('Synthetic privacy marker',false); doStop('QA')")
            assert js("return !document.getElementById('chatOverlay').innerText.includes('Synthetic privacy marker') && document.getElementById('chatOverlay').innerText.includes('Nothing was sent') && localStorage.length===0")
            js("closeChat()")
            nav('guides/')
            assert js("return document.querySelector('h1').textContent.includes('Property and home-service guides')")
            assert js("return document.documentElement.scrollWidth<=innerWidth+1")
            nav('text.html')
            assert js("return document.querySelector('#sms-cta').getAttribute('href').startsWith('sms:') && document.documentElement.scrollWidth<=innerWidth+1")
            print(json.dumps({'width':width,'baselineScroll':old['scroll'],'candidateScroll':new['scroll'],'blog':True,'reviewConsent':True,'chatContactOptions':True,'chatStopDiscard':True,'chatHandoff':True,'guideLibrary':True,'smsDraft':True}))
    finally:call('DELETE',endpoint)
finally:
    proc.terminate();proc.wait(timeout=10);server.shutdown()
print('PASS: loopback Chrome checks at 1440, 900 and 375 CSS px. No forms submitted.')
