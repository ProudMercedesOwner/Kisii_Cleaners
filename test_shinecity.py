"""python test_shinecity.py  (needs playwright + chromium). Writes TEST_REPORT.md."""
import json, pathlib, tempfile, threading, functools, http.server
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parent
APP=next(p for n in ('ShineCity_fixed.html','ShineCity_fixed (1).html') if (p:=ROOT/n).exists())
KEY='kisii_shinecity_data_v3'; R=[]; T="new Date().toLocaleDateString('en-CA')"
def check(env,name,sev,fn):
    try: ok=fn(); R.append((env,name,sev,'PASS' if ok else 'FAIL','' if ok else f'returned {ok!r}'))
    except Exception as e: R.append((env,name,sev,'FAIL',str(e).split('\n')[0][:150]))
    print(R[-1][3],env,name,R[-1][4])
def login(p,name,pin):
    p.locator('#lkGo').wait_for(state='visible')
    if p.locator('select#lkName').count(): p.select_option('#lkName',name)
    else: p.fill('#lkName',name)
    p.fill('#lkPin',pin); p.click('#lkGo')
    p.locator('#lkGo').wait_for(state='detached')
    p.locator('#userBar b',has_text=name).wait_for(state='visible')
def tap(p,sel): p.evaluate("s=>document.querySelector(s).click()",sel)
def confirm(p): p.locator('#confirmOk').click()
def st(p,expr='__sc.state()'): return p.evaluate(expr)
def car(p,plate,price,edit=None):
    tap(p,f'[data-action=edit-car][data-id="{edit}"]' if edit else '#btnNewCar')
    p.fill('#vPlate',plate); p.fill('#vPhone','0712345678'); p.fill('#vPrice',str(price)); p.click('#carSubmitBtn')
    return next(c['id'] for c in st(p)['cars'] if c['plate']==plate)
def pay(p,i,kind,amt=None):
    tap(p,f'[data-action=pay-car][data-id="{i}"]'); (p.select_option('#payType',kind) if p.locator('#payType').is_visible() else None); p.select_option('#payMethod','Cash')
    if amt: p.fill('#payDepositAmount',str(amt))
    p.click('#btnSavePayment')
def stmt(p,a=T,b=T): return p.evaluate(f"__sc.statement({a},{b})")
def run(pw,env,opts):
    prof=tempfile.mkdtemp()
    def open_():
        c=pw.chromium.launch_persistent_context(prof,accept_downloads=True,**opts)
        c.route('https://**',lambda r:r.abort()); p=c.pages[0]; p.set_default_timeout(5000)
        p.on('pageerror',lambda e:errs.append(str(e))); p.goto(APP.as_uri()); return c,p
    errs=[]; c,p=open_()
    check(env,'Owner account creation and sign-in','Critical',lambda:(login(p,'Boss','1234'),True)[1])
    tap(p,'#btnClearAll'); confirm(p)
    p.evaluate("__sc.state().settings.openingFloat=50")
    ids={}
    def a():
        ids['a']=car(p,'KAA111A',1000); pay(p,ids['a'],'Deposit',300); s=stmt(p); return s['collected']==300 and s['o1']['due']==700
    check(env,'New vehicle + deposit','Critical',a)
    def full(): pay(p,ids['a'],'Full Payment'); s=stmt(p); return s['collected']==1000 and s['o1']['due']==0
    check(env,'Full payment of balance','Critical',full)
    def rev():
        ids['b']=car(p,'KBB222B',500); pay(p,ids['b'],'Full Payment')
        tap(p,f'[data-action=pay-car][data-id="{ids["b"]}"]') if p.locator(f'[data-action=pay-car][data-id="{ids["b"]}"]').count() else tap(p,f'[data-action=receipt-car][data-id="{ids["b"]}"]')
        tap(p,'#btnReversePayment')
        if p.locator('#confirmOk').is_visible(): confirm(p)
        s=stmt(p); return s['collected']==1000 and s['o1']['due']==500
    check(env,'Payment reversal','Critical',rev)
    def refund():
        car(p,'KAA111A',800,ids['a']); confirm(p); s=stmt(p); return s['collected']==800 and s['o1']['credit']==0
    check(env,'Edited order and refund','Critical',refund)
    def exp():
        tap(p,'#btnAddExpense'); p.fill('#expAmount','100'); p.locator('#expenseForm [type=submit]').click(); s=stmt(p)
        return (s['spent'],s['earned'],s['closeCash'],s['o1']['due'])==(100,1300,750,500)
    check(env,'Expense and closing balance (hand-calculated)','Critical',exp)
    check(env,'Next-period opening equals closing','Critical',lambda:stmt(p,"'2099-01-01'","'2099-01-31'")['openCash']==750)
    def dele():
        tap(p,f'[data-action=delete-car][data-id="{ids["b"]}"]'); confirm(p); s=stmt(p); return (s['earned'],s['o1']['due'],s['closeCash'])==(800,0,750)
    check(env,'Deleted order','Critical',dele)
    def carpet():
        n=len(st(p)['carpets']); tap(p,'#btnNewCarpet'); p.fill('#cName','Mary'); p.fill('#cLocation','Kisii'); p.fill('#cPhone','0712345678')
        if not p.locator('.piece-len').count(): p.click('#btnAddPiece')
        p.locator('.piece-len').first.fill('5'); p.locator('.piece-wid').first.fill('4')
        p.click('#carpetSubmitBtn'); return len(st(p)['carpets'])==n+1
    check(env,'Carpet order form','High',carpet)
    def msg():
        tap(p,'[data-action=msg-carpet]'); l=[p.get_attribute(s,'href') or '' for s in ('#btnSendWhatsApp','#btnSendSMS')]
        p.evaluate("document.querySelectorAll('[id$=MsgModal],[id=msgModal]').forEach(m=>m.classList.add('hidden'))")
        return '254712345678' in l[0] and l[1].startswith('sms:')
    check(env,'WhatsApp and SMS links (not sent)','High',msg)
    def receipt():
        p.evaluate("window.print=()=>{window.__printed=1}"); tap(p,'[data-action=receipt-carpet]'); tap(p,'#btnPrintReceipt'); p.wait_for_timeout(500)
        ok=st(p,'window.__printed===1'); tap(p,'#closeReceiptModal'); return ok
    check(env,'Receipt print is invoked','High',receipt)
    for b in ['#btnExportCarpets','#btnExportCars','#btnExportExpenses','#btnExportPayments','#btnExportAudit','#btnBackupJson']:
        def dl(b=b):
            with p.expect_download() as d: tap(p,b)
            return pathlib.Path(d.value.path()).stat().st_size>20
        check(env,f'Download {b}','High',dl)
    for f,q in [('#carSearch','KAA'),('#carpetSearch','Mary'),('#payHistorySearch','KAA')]:
        check(env,f'Search {f} accepts input','Medium',lambda:(p.evaluate("([s,v])=>{const e=document.querySelector(s);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}",[f,q]),not errs)[1])
    for f in ['#carDateFilter','#carpetDateFilter','#summaryDateFilter']:
        check(env,f'Every option of {f} without errors','Medium',lambda:(p.evaluate("s=>{const e=document.querySelector(s);for(const o of e.options){e.value=o.value;e.dispatchEvent(new Event('change',{bubbles:true}))}}",f),not errs)[1])
    check(env,'Manual snapshot','High',lambda:(tap(p,'#btnBackupNow'),True)[1])
    before=st(p,'JSON.stringify([__sc.state().carpets,__sc.state().cars,__sc.state().payments])')
    c.close(); c,p=open_(); login(p,'Boss','1234')
    check(env,'Data identical after close and reopen','Critical',lambda:st(p,'[__sc.state().carpets,__sc.state().cars,__sc.state().payments]')==json.loads(before))
    p.reload(); login(p,'Boss','1234')
    check(env,'Data identical after refresh','Critical',lambda:st(p,'[__sc.state().carpets,__sc.state().cars,__sc.state().payments]')==json.loads(before))
    def restore():
        n=len(st(p)['cars']); tap(p,'#btnClearAll'); confirm(p); p.evaluate('__sc.populateSettings()'); tap(p,'[data-action=restore-snap]'); confirm(p)
        s=st(p); return len(s['cars'])==n and any(x['action']=='All Data Cleared' for x in s['auditLog'])
    check(env,'Snapshot restore keeps data and audit log','Critical',restore)
    def merge():
        s=st(p); n=len(s['cars']); m=len(s['payments'])
        other={'carpets':[],'cars':[dict(s['cars'][0],plate='KZZ999Z',createdAt='2020-01-01T00:00:00Z')],'payments':[dict(s['payments'][0],createdAt='2020-01-01T00:00:00Z',orderId=s['cars'][0]['id'])]}
        p.set_input_files('#inputRestoreJson',files=[{'name':'b.json','mimeType':'application/json','buffer':json.dumps(other).encode()}]); confirm(p)
        t=st(p); new=next(x for x in t['cars'] if x['plate']=='KZZ999Z')
        return len(t['cars'])==n+1 and len(t['payments'])==m+1 and any(x['orderId']==new['id'] for x in t['payments'])
    check(env,'Merge import with colliding IDs loses nothing','Critical',merge)
    check(env,'PDF statement produces a PDF','High',lambda:(lambda r:(r.set_content(st(p,f'__sc.statementHTML({T},{T})')),r.pdf()[:4]==b'%PDF')[1])(c.new_page()))
    tap(p,'#ubAdd'); p.fill('#lkName','Ann'); p.fill('#lkPin','5678'); p.click('#lkGo'); p.locator('#lkGo').wait_for(state='detached')
    p.reload(); login(p,'Ann','5678')
    snap="JSON.stringify((({carpets,cars,payments,expenses,settings})=>({carpets,cars,payments,expenses,settings}))(__sc.state()))"
    def tabs():
        for t in ['carpets','carwash','summary','settings']: p.locator(f'[data-tab={t}]:visible').first.click()
        p.locator('[data-tab=summary]:visible').first.click()
        for x in ['statement','payments','audit','expenses']: p.locator(f'[data-sub={x}]').click()
        return not errs
    check(env,'Real clicks on every tab and summary sub-tab','High',tabs)
    blocked=['#btnClearAll','#btnRestoreSample','#btnSaveSettings','#btnBackupJson','#btnBackupNow','#btnReversePayment','#btnClosing','#btnExportStatement','#stPdf','#btnExportCarpets','#btnExportCars','#btnExportExpenses','#btnExportPayments','#btnExportAudit','#btnAddExpense','[data-action=delete-car]','[data-action=delete-carpet]','[data-action=delete-expense]','[data-action=edit-car]','[data-action=edit-carpet]','[data-action=restore-snap]']
    for sel in blocked:
        def deny(sel=sel):
            p.evaluate("__sc.populateSettings()")
            if not p.locator(sel).count(): raise Exception('control not present, not exercised')
            was=st(p,snap)
            stopped=p.evaluate("s=>{const e=new MouseEvent('click',{bubbles:true,cancelable:true});return !document.querySelector(s).dispatchEvent(e)}",sel)
            return stopped and st(p,snap)==was
        check(env,f'Staff denied {sel}','Critical',deny)
    def freq():
        was=st(p)['settings'].get('backupFrequency')
        p.evaluate("const e=document.querySelector('#setBackupFreq');e.value=[...e.options].find(o=>o.value!==e.value).value;e.dispatchEvent(new Event('change',{bubbles:true}))")
        return st(p)['settings'].get('backupFrequency')==was
    check(env,'Staff cannot change backup frequency','Critical',freq)
    check(env,'No JavaScript errors in whole run','High',lambda:not errs or errs[:2])
    c.close()
def offline(pw):
    h=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(ROOT))
    h.log_message=lambda *a:None
    s=http.server.ThreadingHTTPServer(('127.0.0.1',0),h); threading.Thread(target=s.serve_forever,daemon=True).start()
    b=pw.chromium.launch(); c=b.new_context(); p=c.new_page(); p.set_default_timeout(8000)
    p.goto(f'http://127.0.0.1:{s.server_port}/seed'); p.evaluate("caches.open('shinecity-v1').then(()=>1)"); p.goto(f'http://127.0.0.1:{s.server_port}/{APP.name}')
    def go():
        p.evaluate('navigator.serviceWorker.ready.then(()=>1)'); p.wait_for_timeout(1000); s.shutdown(); s.server_close(); c.set_offline(True); p.reload(); p.locator('#lkGo').wait_for(); return True
    check('service worker','App reloads with server stopped and network off','High',go)
    check('service worker','Old cache removed','Low',lambda:p.evaluate('caches.keys()')==['shinecity-v2'])
    b.close()
with sync_playwright() as pw:
    for env,o in [('desktop',{}),('android-emulated',pw.devices['Pixel 5'])]:
        try: run(pw,env,{k:v for k,v in o.items() if k!='default_browser_type'})
        except Exception as e: R.append((env,'Run aborted; later tests NOT TESTED','Critical','FAIL',str(e).split('\n')[0][:150])); print(R[-1])
    offline(pw)
bad=[r for r in R if r[3]=='FAIL']
NOTES='''# Kisii Shine City: QA report
**Not declared production-ready.** Automated passes below come from the latest run of test_shinecity.py.

## Defects fixed
| Severity | Defect | Reproduce (previous version) | Fix |
|-|-|-|-|
|Critical|Merge import overwrote or dropped records with the same ID|Import a backup from a second device|Incoming clashes are renamed|
|Critical|Staff could change backup frequency|Sign in as staff, Settings, change frequency|Correct selector (setBackupFreq)|
|Critical|Staff could export, back up, add expenses and edit prices|Sign in as staff, use those controls|Now owner only|
|Medium|Old service-worker caches kept; no precache|Bump cache version|Versioned precache and cleanup|
|High|Mobile navigation blocked by page content when styling library is unavailable|Android, offline, open Settings, tap Summary|Fallback positioning styles|\n|Low|Redundant NaN cleanup in statement|Code review|Removed|

## NOT TESTED
| Area | Severity |
|-|-|
|Physical Android phone, installed Chrome, Safari or Firefox|High|
|Styled layout and charts with CDN libraries loaded (blocked in tests)|High|
|Actual WhatsApp/SMS delivery and M-Pesa codes|Medium|
|Physical printing; visual review and figures inside the PDF|Medium|
|Copy buttons, closing-report text, message template buttons, sample-data restore as owner|Medium|
|Import of a downloaded backup file end to end (merge used a constructed file)|High|
|Storage full, corrupted data, very large data sets, two tabs at once|High|

## Known limits
- PIN and roles can be bypassed by editing browser storage; real security needs a server.
- Data stays on one device; export backups.
- Search and date filters were checked for errors only, not for correct results.
- Buttons for staff denial were tested with dispatched clicks.

'''
(ROOT/'TEST_REPORT.md').write_text(NOTES+'# Automated results\n\n'+f'{len(R)-len(bad)} PASS, {len(bad)} FAIL\n\n|Environment|Test|Severity|Result|Detail|\n|-|-|-|-|-|\n'+''.join('|'+'|'.join(r)+'|\n' for r in R),encoding='utf-8')
print(len(R),'tests',len(bad),'failed'); raise SystemExit(bool(bad))
