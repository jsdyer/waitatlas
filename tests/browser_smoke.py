"""Real captured waits, source units, aggregate scope and mobile layout."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import os,shutil,tempfile,threading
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
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'));page=browser.new_page(viewport={'width':1280,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/assets/tool-metrics.js',lambda r:r.fulfill(status=200,body=''))
                page.goto(f'http://127.0.0.1:{server.server_port}/waitatlas/');page.wait_for_function("document.querySelector('#message').textContent.includes('published period')")
                assert page.locator('#region').input_value()=='All Health Authorities';assert page.locator('#summary article').count()==1;assert 'weeks' in page.locator('#summary').inner_text();assert page.locator('#kind').is_disabled()
                # The period controls follow published options, including nonconsecutive dates.
                published=page.locator('#period option').evaluate_all('items=>items.map(o=>o.value)')
                assert len(published)>1 and page.locator('#later').is_disabled()
                original=page.url
                page.locator('#earlier').click()
                assert page.locator('#period').input_value()==published[1]
                assert page.locator('#selected-period').inner_text()==published[1]
                assert page.locator('#chart button[aria-current]').inner_text()==published[1]
                assert original!=page.url
                page.locator('#later').click()
                assert page.url==original
                page.locator('#chart button').first.click()
                assert page.locator('#period').input_value()==published[min(15,len(published)-1)]
                assert page.locator('#report:focus').count()==1
                page.locator('#chart button').last.click()
                assert page.url==original
                page.set_viewport_size({'width':390,'height':844})
                assert page.locator('#province').bounding_box()['y'] < 680
                page.locator('.filter-heading a').click()
                assert page.url.endswith('#report')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.set_viewport_size({'width':1280,'height':900})
                physician = page.locator('#summary a[href*="/doctorcompass/"]')
                assert physician.get_attribute('href')=='https://coolcode.ca/doctorcompass/#region=BC&goal=check'
                assert physician.get_attribute('referrerpolicy')=='no-referrer'
                page.locator('#province').select_option('NS');page.wait_for_function("document.querySelector('#province').value==='NS' && !document.querySelector('#kind').disabled")
                assert page.locator('#region').input_value()=='Total';assert 'days' in page.locator('#summary').inner_text();page.locator('#kind').select_option('consult');assert 'Referral to surgical consult' in page.locator('#summary').inner_text()
                assert physician.get_attribute('href')=='https://coolcode.ca/doctorcompass/#region=NS&goal=check'
                page.reload();page.wait_for_function("document.querySelector('#message').textContent.includes('published period')");assert page.locator('#kind').input_value()=='consult'
                with page.expect_download()as download:page.locator('#export').click()
                assert download.value.suggested_filename.endswith('.csv')
                page.screenshot(path=str(screenshots/'desktop.png'),full_page=True);page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(screenshots/'mobile.png'),full_page=True);page.set_viewport_size({'width':320,'height':780})
                guide = f'http://127.0.0.1:{server.server_port}/waitatlas/procedures/bc-cataract-surgery/'
                page.goto(guide)
                assert 'half of completed' in page.locator('.intro').inner_text()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.locator('.region-link').filter(has_text='Fraser').click()
                page.wait_for_function("document.querySelector('#region').value==='Fraser'")
                page.goto(guide)
                page.locator('.bc-comparison summary').click()
                facility = page.locator('.bc-comparison li a').first
                name = facility.inner_text()
                facility.click()
                page.wait_for_function("name=>document.querySelector('#facility').value===name",arg=name)
                page.select_option('#province','MB')
                page.wait_for_function("document.querySelector('#summary').textContent.includes('weeks')")
                assert page.locator('#kind').is_hidden()
                assert '90th' not in page.inner_text('#summary')
                page.select_option('#procedure','Hip Replacement')
                page.wait_for_function("document.querySelector('#facility').value==='Provincial'")
                assert 'weeks' in page.inner_text('#summary')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.select_option('#province','QC')
                page.wait_for_function("document.querySelector('#summary').textContent.includes('Cases still waiting')")
                page.select_option('#procedure','Orthopaedic surgery')
                page.wait_for_function("document.querySelector('#message').textContent.includes('Orthopaedic surgery')")
                assert 'Over 1 year' in page.inner_text('#summary')
                assert page.locator('#facility').is_hidden()
                assert 'median' not in page.inner_text('#summary').lower()
                page.select_option('#region','Outaouais (RSS07)')
                page.select_option('#period',index=1)
                result=page.inner_text('#summary')
                page.reload()
                page.wait_for_function("document.querySelector('#message').textContent.includes('Orthopaedic surgery')")
                assert page.inner_text('#summary')==result
                with page.expect_download() as export:page.click('#export')
                assert 'waiting_over_1_year' in export.value.path().read_text()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.screenshot(path=str(screenshots/'quebec.png'))
                page.select_option('#province','NB')
                page.wait_for_selector('#summary a[href*="gnb.ca"]')
                page.select_option('#procedure','Hip Replacement')
                page.wait_for_selector('#summary a[href*="gp=18"]')
                assert 'Province-wide' in page.inner_text('#summary')
                assert page.locator('#facility').is_hidden()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.select_option('#province','NL')
                page.wait_for_selector('#summary a[href*="gov.nl.ca"]')
                page.select_option('#region','Central Zone')
                page.select_option('#period','Apr–Jun 2024')
                assert 'Historical zone report' in page.inner_text('#summary')
                assert '234 days' in page.inner_text('#summary')
                page.reload()
                page.wait_for_selector('#summary a[href*="gov.nl.ca"]')
                assert page.input_value('#region')=='Central Zone'
                assert page.input_value('#period')=='Apr–Jun 2024'
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                with page.expect_download() as export:page.click('#export')
                assert 'total-hip-replacement-surgery' in export.value.path().read_text()
                page.select_option('#province','AB')
                page.wait_for_selector('#summary a[href*="open.alberta.ca"]')
                page.select_option('#procedure','Hip Replacement')
                page.wait_for_function("document.querySelector('#message').textContent.includes('Hip Replacement')")
                page.select_option('#period','2025-26')
                assert '19.3 weeks' in page.inner_text('#summary')
                page.select_option('#procedure','Breast cancer surgery')
                page.wait_for_function("document.querySelector('#message').textContent.includes('Breast cancer surgery')")
                page.select_option('#period','2025-26')
                assert '28 days' in page.inner_text('#summary')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.select_option('#province','SK')
                page.wait_for_selector('#summary a[href*="Mediantrend"]')
                page.select_option('#period','Apr 2020')
                assert '0 days' in page.inner_text('#summary')
                page.select_option('#procedure','All surgeries by quarter and hospital area')
                page.wait_for_selector('#summary a[href*="Percentile3mth"]')
                page.select_option('#region','Regina')
                if page.input_value('#period')!='Apr–Jun 2026':page.select_option('#period','Apr–Jun 2026')
                assert '250 days' in page.inner_text('#summary')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.select_option('#province','ON')
                page.wait_for_selector('#summary a[href*="ontariohealth.ca"]')
                page.select_option('#procedure','Orthopaedic Surgery')
                page.wait_for_function("document.querySelector('#message').textContent.includes('Orthopaedic Surgery')")
                assert '58,718' in page.inner_text('#summary')
                assert 'Jan–Sep 2022' in page.inner_text('#summary')
                assert 'median' not in page.inner_text('#summary').lower()
                with page.expect_download() as export:page.click('#export')
                header=export.value.path().read_text().splitlines()[0]
                assert 'average_waiting' in header and 'median' not in header
                page.reload()
                page.wait_for_selector('#summary a[href*="ontariohealth.ca"]')
                assert '58,718' in page.inner_text('#summary')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert not errors,errors
                browser.close()
        finally:server.shutdown()
if __name__=='__main__':main()
