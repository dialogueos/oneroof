#!/usr/bin/env python3
"""Official public topic-index watch; URL candidates only; no article copying or publishing."""
import datetime as dt, json, re, sys, urllib.request, urllib.parse, urllib.error, urllib.robotparser
from html.parser import HTMLParser
INDEXES=[
 ("https://www.energy.gov/save/home-upgrades","www.energy.gov","/energysaver/","energy and home improvements",
  r"\b(?:appliances|solar|water|heating|doors|air-sealing|ventilation|windows|home-energy|insulation|cooling|heat-pump)\b"),
 ("https://www.epa.gov/watersense/start-saving","www.epa.gov","/watersense/","water efficiency and maintenance",
  r"\b(?:maintenance|bathroom|watering|sprinkler|landscape|pool|water-efficiency|toilets|showerheads|faucets|irrigation|leak|homes)\b")
]
UA="OneRoofOfficialTopicWatch/1.0"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None
OPENER=urllib.request.build_opener(NoRedirect())
def fetch(url):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"text/html,text/plain"})
    with OPENER.open(req,timeout=15) as r:
        if r.geturl()!=url:raise ValueError("redirect not allowed")
        raw=r.read(2000001)
        if len(raw)>2000000:raise ValueError("source too large")
        return raw.decode("utf-8","replace")
class Links(HTMLParser):
    def __init__(self,index,host,prefix,pattern):
        super().__init__();self.index=index;self.host=host;self.prefix=prefix;self.pattern=pattern;self.urls=set()
    def handle_starttag(self,tag,attrs):
        if tag!="a":return
        src=dict(attrs).get("href","")
        if not isinstance(src,str):return
        p=urllib.parse.urlsplit(urllib.parse.urljoin(self.index,src))
        if p.username or p.password or p.scheme!="https" or p.hostname!=self.host or p.port not in (None,443):return
        if not p.path.startswith(self.prefix) or not re.fullmatch(r"/[a-z0-9/-]+",p.path) or ".." in p.path:return
        url="https://"+self.host+p.path.rstrip("/")
        if re.search(self.pattern,p.path,re.I) and url!=self.index:self.urls.add(url)
def extract(index,html):
    u,h,pre,cat,pat=index;p=Links(u,h,pre,pat);p.feed(html)
    return p.urls
def main():
    with open("content-automation/sources.json",encoding="utf-8") as f:
        seen={s["url"].rstrip("/") for s in json.load(f).values()}
    fixture='<a href="/watersense/watering-tips?utm=1#x">a</a><a href="/watersense/watering-tips">b</a><a href="https://evil.test/watersense/watering-tips">c</a><a href="/watersense/media-room">d</a>'
    assert extract(INDEXES[1],fixture)=={"https://www.epa.gov/watersense/watering-tips"}
    assert not extract(INDEXES[0],'<a href="/articles/political-topic">skip</a>')
    if "--self-test" in sys.argv:print("2/2 topic-watch tests passed");return 0
    checked=[];candidates=[];partial=False
    for index in INDEXES:
        u,h,pre,cat,pat=index
        try:
            robots=urllib.robotparser.RobotFileParser()
            try:r=fetch("https://"+h+"/robots.txt")
            except urllib.error.HTTPError as e:
                if e.code!=404:raise
                r=""
            robots.parse(r.splitlines())
            if not robots.can_fetch(UA,u):raise PermissionError("robots disallows index")
            urls=extract(index,fetch(u))
            if not urls:raise ValueError("No recognized topic links; source structure may have changed")
            new=sorted(urls-seen)[:12]
            candidates.extend({"url":x,"category":cat,"state":"research candidate; not a verified new article"} for x in new)
            seen.update(new);checked.append({"index":u,"state":"ok","dedupedCandidateCount":len(new)})
        except Exception as e:
            checked.append({"index":u,"state":"hold","errorType":type(e).__name__});partial=True
    print(json.dumps({"checkedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"coverage":"partial" if partial else "checked","checks":checked,"candidates":candidates,"note":"Public official URLs only; deduped within this run and against the reviewed queue sources. Cross-run novelty not established. No source article text copied and nothing published."},indent=2))
    return 2 if partial else 0
if __name__=="__main__":sys.exit(main())
