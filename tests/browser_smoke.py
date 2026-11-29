"""Real captured waits, source units, aggregate scope and mobile layout."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import shutil,tempfile,threading
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
def main():
    screenshots=ROOT/'browser-checks';screenshots.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory()as temp:
        shutil.copytree(ROOT/'dist',Path(temp)/'waitatlas');server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=temp));threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright()as p:
                browser=p.chromium.launch();page=browser.new_page(viewport={'width':1280,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/assets/tool-metrics.js',lambda r:r.fulfill(status=200,body=''))
                page.goto(f'http://127.0.0.1:{server.server_port}/waitatlas/');page.wait_for_function("document.querySelector('#message').textContent.includes('published period')")
                assert page.locator('#region').input_value()=='All Health Authorities';assert page.locator('#summary article').count()==1;assert 'weeks' in page.locator('#summary').inner_text();assert page.locator('#kind').is_disabled()
                page.locator('#province').select_option('NS');page.wait_for_function("document.querySelector('#province').value==='NS' && !document.querySelector('#kind').disabled")
                assert page.locator('#region').input_value()=='Total';assert 'days' in page.locator('#summary').inner_text();page.locator('#kind').select_option('consult');assert 'Referral to surgical consult' in page.locator('#summary').inner_text()
                page.reload();page.wait_for_function("document.querySelector('#message').textContent.includes('published period')");assert page.locator('#kind').input_value()=='consult'
                with page.expect_download()as download:page.locator('#export').click()
                assert download.value.suggested_filename.endswith('.csv')
                page.screenshot(path=str(screenshots/'desktop.png'),full_page=True);page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(screenshots/'mobile.png'),full_page=True);assert not errors,errors;browser.close()
        finally:server.shutdown()
if __name__=='__main__':main()
