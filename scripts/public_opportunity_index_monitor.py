#!/usr/bin/env python3
"""Public-only municipal opportunity index monitor. Aggregate stdout, exit 2 on incomplete coverage."""
import argparse, datetime as dt, hashlib, json, re, sys, urllib.error, urllib.parse, urllib.request, urllib.robotparser
from html.parser import HTMLParser
from html import unescape
CITY = "https://www.miami.gov/My-Government/Departments/Department-of-Real-Estate-Asset-Management-DREAM/Real-Estate-Opportunities"
COUNTY = "https://www.miamidade.gov/global/business/realestate/surplus-real-properties-for-sale.page"
CLERK = "https://www.miamidade.realforeclose.com/"
HOSTS = {"www.miami.gov","www.miamidade.gov","www.miamidade.realforeclose.com"}
UA = "PublicOpportunityIndexMonitor/1.0"
MAX_BYTES = 2000000
UTC = dt.timezone.utc
def now(): return dt.datetime.now(UTC).isoformat()
def checked_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None,443):
        raise ValueError("URL outside authorized public registry")
    return url
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None
opener = urllib.request.build_opener(NoRedirect())
def request(url, limit=MAX_BYTES):
    req = urllib.request.Request(checked_url(url), headers={"User-Agent":UA,"Accept":"text/html,application/json","Cache-Control":"no-cache"})
    with opener.open(req, timeout=20) as resp:
        body=resp.read(limit+1)
        if len(body)>limit: raise ValueError("response exceeds bounded size")
        return body, dict(resp.headers)
def robots_allowed(url):
    p=urllib.parse.urlsplit(checked_url(url))
    root=f"{p.scheme}://{p.netloc}/robots.txt"
    try:
        body,_=request(root,200000)
    except urllib.error.HTTPError as e:
        if e.code==404: return True
        raise
    parser=urllib.robotparser.RobotFileParser()
    parser.parse(body.decode("utf-8",errors="replace").splitlines())
    return parser.can_fetch(UA,url)
def fetch(url):
    if not robots_allowed(url): raise PermissionError("robots.txt disallows request")
    b,h=request(url)
    return b,h
class Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.text=[];self.links=[]; self.a=None;self.ignore=0
    def handle_starttag(self, tag, attrs):
        if tag in ("script","style"):self.ignore+=1
        if tag=="a":self.a=[dict(attrs).get("href",""),[]]
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.ignore=max(0,self.ignore-1)
        if tag=="a" and self.a is not None:
            self.links.append((self.a[0]," ".join(self.a[1]).strip()));self.a=None
    def handle_data(self,data):
        if self.ignore:return
        v=" ".join(data.split())
        if v:self.text.append(v)
        if v and self.a is not None:self.a[1].append(v)
def city_parse(body):
    html=body.decode("utf-8",errors="replace")
    pattern=r"<!--normalTemplateStart-->(.*?)<!--normalTemplateEnd-->"
    fragments=re.findall(pattern,html,re.S)
    if len(fragments)!=1: raise ValueError("City main template shape changed or unavailable")
    e=Extract();e.feed(fragments[0])
    title="Real Estate Opportunities"
    intro="Real Estate Opportunities - includes RFPs and current invitations to bid (ITB) for City-owned surplus properties. Any active opportunities will appear below."
    if e.text[:2] != [title,intro]: raise ValueError("City page identification or opportunity disclaimer changed")
    if len(e.text)==2 and not e.links:
        return {"state":"verified_empty_index","records":[],"notice":"Official City index contained no notice entries; not county-wide coverage."}
    # Notice text may include private names; do not retain arbitrary text. Only official links with matching use keywords.
    candidates=[]
    for href,label in e.links:
        url=urllib.parse.urljoin(CITY,href);p=urllib.parse.urlsplit(url)
        if p.scheme=="https" and p.hostname=="www.miami.gov" and re.search(r"\b(?:lots?|land|surplus|bid|rfp|itb)\b",label,re.I):
            # Do not treat an index link as verified active status; the notice detail needs a specific adapter.
            candidates.append({"officialUrl":url,"type":"notice_unknown","stage":"HOLD","reasons":["Notice discovered; deadline/status/parcel and land use must be independently verified"]})
    return {"state":"needs_notice_review","records":candidates,"notice":"Index content changed; not interpreted as confirmed sale."}
def county_parse(body):
    html=body.decode("utf-8",errors="replace")
    if not re.search(r'<h1[^>]*>\s*Surplus Real Estate Properties for Sale\s*</h1>',html,re.I):
        raise ValueError("County surplus page heading not recognized")
    desc=re.findall(r'<div class="content__general__description">(.*?)</div>',html,re.S)
    matches=[x for x in desc if "Select a property below to view auction details" in x]
    if len(matches)!=1:raise ValueError("County sale list structure changed")
    e=Extract();e.feed(matches[0]);records=[];out_of_scope=0
    for href,label in e.links:
        p=urllib.parse.urlsplit(href)
        asset=re.fullmatch(r"/(?:en/)?asset/(\d+)/(\d+)/?",p.path)
        if p.scheme!="https" or p.hostname!="www.govdeals.com" or not asset:continue
        if re.search(r"\bcourthouse\b",label,re.I):
            out_of_scope+=1;continue
        # Allowlisted auction URL and identifier only. Do not copy arbitrary labels into data.
        records.append({"officialUrl":href,"opportunityId":"govdeals:"+"/".join(asset.groups()),"type":"notice_unknown","stage":"HOLD","reasons":["Official County index linked this asset; auction detail, deadline, status, parcel and property type not verified"]})
    if not records and out_of_scope==0:raise ValueError("County list returned no recognized asset links; cannot verify emptiness")
    return {"state":"verified_index_out_of_scope_only" if not records else "needs_notice_review","outOfScopeCount":out_of_scope,"records":records,"notice":"County index checked. No positive auction detail verified."}
def run(get=fetch):
    sourceChecks=[];partial=False
    for name,url,adapter in [("city_dream",CITY,city_parse),("county_surplus",COUNTY,county_parse),("clerk_auction",CLERK,None)]:
        began=now()
        try:
            b,h=get(url)
            source={"source":name,"checkedAt":began,"httpStatus":200,"sha256":hashlib.sha256(b).hexdigest()}
            if adapter:
                result=adapter(b)
                source.update({"state":result["state"],"holdCount":len(result["records"]),"outOfScopeCount":result.get("outOfScopeCount",0)})
                if result["state"] not in ("verified_empty_index","verified_index_out_of_scope_only"):partial=True
            else:
                source.update({"state":"retrieved_unparsed","holdCount":None,"outOfScopeCount":None});partial=True
        except Exception as e:
            partial=True
            source={"source":name,"checkedAt":began,"state":"error","httpStatus":getattr(e,"code",None),"errorType":type(e).__name__}
        sourceChecks.append(source)
    return {"checkedAt":now(),"coverage":"PARTIAL" if partial else "COMPLETE_FOR_SUPPORTED_INDEX","sourceChecks":sourceChecks,"eligibleCount":0,"holdCount":sum(s.get("holdCount") or 0 for s in sourceChecks),"note":"Aggregate source status only. No verified positive listing-detail parser. Zero eligible does not establish zero opportunities."}, (2 if partial else 0)
FIXTURE=b"""<!--normalTemplateStart--><h1 class='oc-page-title '>Real Estate Opportunities</h1><div class='grid'><p>Real Estate Opportunities - includes RFPs and current invitations to bid (ITB) for City-owned surplus properties. Any active opportunities will appear below.&nbsp;</p></div><!--normalTemplateEnd-->"""
def selftest():
    assert city_parse(FIXTURE)["state"]=="verified_empty_index"
    assert city_parse(FIXTURE.replace(b"</div>",b'<a href="/notice/123">Vacant land bid</a></div>'))["records"][0]["stage"]=="HOLD"
    try:city_parse(b"<html>Access Denied</html>");raise AssertionError("expected parse failure")
    except ValueError:pass
    try:city_parse(FIXTURE.replace(b"Any active opportunities",b"All past opportunities"));raise AssertionError("expected marker failure")
    except ValueError:pass
    def fake(url):
        if url==CITY:return FIXTURE,{}
        raise urllib.error.HTTPError(url,403,"Forbidden",{},None)
    result,code=run(fake)
    assert code==2 and result["coverage"]=="PARTIAL" and result["eligibleCount"]==0
    cf=b'<h1>Surplus Real Estate Properties for Sale</h1><div class="content__general__description"><p>Select a property below to view auction details and bidding information.</p><a href="https://www.govdeals.com/en/asset/999/999">Example Courthouse</a></div>'
    assert county_parse(cf)["state"]=="verified_index_out_of_scope_only"
    assert county_parse(cf.replace(b"Example Courthouse",b"Vacant land"))["records"][0]["stage"]=="HOLD"
    try:county_parse(cf.replace(b"/asset/999/999",b"/unknown"));raise AssertionError("expected county parse failure")
    except ValueError:pass
    def fake_notice(url):
        if url==CITY:return FIXTURE.replace(b"</div>",b'<a href="/notice/123">Vacant land bid</a></div>'),{}
        if url==COUNTY:return cf.replace(b"Example Courthouse",b"Vacant land"),{}
        raise urllib.error.HTTPError(url,403,"Forbidden",{},None)
    public,code=run(fake_notice)
    assert code==2 and public["holdCount"]==2 and "notice/123" not in json.dumps(public) and "999/999" not in json.dumps(public)
    print("9/9 self-tests passed",file=sys.stderr)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:selftest();sys.exit(0)
    result,exitcode=run();print(json.dumps(result,indent=2));sys.exit(exitcode)