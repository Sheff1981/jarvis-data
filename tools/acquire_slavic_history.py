"""Stage original historical texts from independently identified Wikimedia pages."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import time
import urllib.parse
import urllib.request

catalog=json.loads(Path("catalog/slavic-history.json").read_text(encoding="utf-8"))
root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=False)
api="https://ru.wikisource.org/w/api.php?"
def query(**params):
    params.update(format="json",formatversion=2)
    req=urllib.request.Request(api+urllib.parse.urlencode(params),headers={"User-Agent":"JARVIS-History-Corpus/1.0 (educational research; paced requests)"})
    with urllib.request.urlopen(req,timeout=45) as r:
        if urllib.parse.urlsplit(r.geturl()).hostname!="ru.wikisource.org":
            raise ValueError("Unexpected response host")
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024: raise ValueError("Response budget")
    obj=json.loads(raw)
    if "error" in obj: raise ValueError(str(obj["error"]))
    time.sleep(2)
    return obj
class Prose(HTMLParser):
    def __init__(self):
        super().__init__();self.parts=[];self.depth=0
    def handle_starttag(self,tag,attrs):
        if tag in ("p","blockquote"): self.depth+=1
    def handle_endtag(self,tag):
        if tag in ("p","blockquote") and self.depth:
            self.depth-=1;self.parts.append("\n")
    def handle_data(self,data):
        if self.depth: self.parts.append(data)
seen=set();records=[];failures=[]
for source in catalog["sources"]:
    title=source["title"]
    candidates=[title]
    if source["subpages"]:
        # Discover pages within this work only, never crawl arbitrary links.
        prefix=title.removesuffix("/ДО")+"/"
        try:
            q=query(action="query",list="allpages",apprefix=prefix,apnamespace=0,aplimit=100)
            candidates.extend(x["title"] for x in q["query"]["allpages"] if x["title"].startswith(prefix))
        except Exception as exc:
            failures.append({"title":title,"stage":"discover","error":str(exc)})
    for name in dict.fromkeys(candidates):
        try:
            page=query(action="parse",page=name,prop="text|revid",redirects=1)["parse"]
            canonical=page["title"]
            if canonical!=name and not canonical.startswith(title.removesuffix("/ДО")+"/"):
                raise ValueError("Unexpected redirect")
            parser=Prose();parser.feed(page["text"])
            text="\n".join(p.strip() for p in "".join(parser.parts).splitlines() if p.strip())
            if len(text)<300: continue
            data=text.encode("utf-8")
            sha=hashlib.sha256(data).hexdigest()
            if sha in seen: continue
            seen.add(sha)
            filename=f"{page['pageid']}-{page['revid']}.txt"
            (root/filename).write_bytes(data)
            records.append({**source,"page":canonical,"pageid":page["pageid"],"revision":page["revid"],"url":"https://ru.wikisource.org/wiki/"+urllib.parse.quote(canonical.replace(" ","_")),"file":filename,"sha256":sha,"bytes":len(data),"training_approved":False,"interpretation_label":source["kind"]})
        except Exception as exc:
            failures.append({"title":name,"stage":"fetch","error":str(exc)})
manifest={"reference":catalog["reference"],"records":records,"failures":failures,"training_approved":False,"limitations":"Extracted paragraphs only; verify edition, completeness, annotation rights and historical claims before admission."}
(root/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print("HISTORY_STAGED",len(records),"bytes",sum(r["bytes"] for r in records),"failures",len(failures),flush=True)
if not records: raise SystemExit("No text staged")
