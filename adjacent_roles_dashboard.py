#!/usr/bin/env python3
"""Runs the job bot and publishes a role-focused adjacent-jobs dashboard for GitHub Pages."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import job_bot as b

DOCS = Path("docs")
DATA = DOCS / "jobs.json"
KEEP_DAYS = 30
MAX_NEW_PER_RUN = 100

# Role families surfaced in the dashboard. The upstream job_bot.py must also
# search/score these titles so relevant postings make it into jobs.json.
TARGET_ROLE_FAMILIES = {
    "implementation": [
        "HubSpot Implementation Specialist", "CRM Implementation Specialist",
        "Marketing Automation Specialist", "Salesforce Administrator",
        "CRM Specialist", "Implementation Consultant", "Onboarding Specialist",
    ],
    "revops": [
        "Revenue Operations Analyst", "Revenue Operations Specialist",
        "Revenue Operations Coordinator", "GTM Operations Analyst",
        "Commercial Operations Analyst",
    ],
    "salesops": [
        "Sales Operations Analyst", "Sales Operations Specialist",
        "Sales Operations Coordinator", "Sales Systems Analyst",
        "Sales Enablement Operations Specialist",
    ],
    "marketingops": [
        "Marketing Operations Specialist", "Marketing Operations Analyst",
        "Marketing Automation Specialist", "Lifecycle Operations Specialist",
        "Campaign Operations Specialist", "MarTech Specialist",
    ],
    "gtm": [
        "GTM Operations Specialist", "Business Operations Analyst",
        "Customer Success Operations Specialist", "Client Operations Analyst",
        "Partner Operations Specialist", "Onboarding Operations Specialist",
    ],
    "analytics": [
        "Business Analyst", "Operations Analyst", "Sales Analyst",
        "Revenue Analyst", "Commercial Analyst", "GTM Analyst",
    ],
}

TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Adjacent Roles Job Dashboard</title>
<style>
:root{--bg:#f8f9fb;--fg:#172033;--mut:#647084;--line:#e2e7ef;--card:#fff;--acc:#3157d5;--ok:#087443;--warn:#9a5b08;--soft:#eef2ff}
@media(prefers-color-scheme:dark){:root{--bg:#11151d;--fg:#edf1f8;--mut:#a0aabc;--line:#2a3342;--card:#191f2a;--acc:#91a8ff;--ok:#67d6a0;--warn:#f1bd6b;--soft:#242d48}}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--fg)}
header{padding:26px max(20px,calc((100vw - 1180px)/2));background:var(--card);border-bottom:1px solid var(--line)}
h1{margin:0;font-size:25px;letter-spacing:-.5px}.sub{color:var(--mut);margin-top:5px;font-size:14px}
main{max-width:1180px;margin:auto;padding:20px}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:16px}
.kpi,.panel,.job{background:var(--card);border:1px solid var(--line);border-radius:12px}
.kpi{padding:15px}.kpi strong{display:block;font-size:25px;letter-spacing:-.5px}.kpi span{font-size:12px;color:var(--mut)}
.panel{padding:14px;margin-bottom:14px}.filters{display:grid;grid-template-columns:2fr 1.2fr 1.1fr 1fr 1fr;gap:9px}
input,select{font:inherit;padding:9px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);min-width:0;width:100%}
.checks{display:flex;flex-wrap:wrap;gap:16px;margin-top:12px;color:var(--mut);font-size:13px}
.checks label{display:flex;align-items:center;gap:6px}.checks input{width:auto}
.rolechips{display:flex;flex-wrap:wrap;gap:7px;margin-top:12px}
.chip{border:1px solid var(--line);background:var(--bg);color:var(--fg);border-radius:999px;padding:6px 10px;font-size:12px;cursor:pointer}
.chip.active{background:var(--soft);border-color:var(--acc);color:var(--acc);font-weight:650}
.meta{color:var(--mut);font-size:13px}.resultshead{display:flex;justify-content:space-between;gap:12px;align-items:center;margin:18px 2px 10px}
.jobs{display:grid;gap:10px}.job{padding:15px;display:grid;grid-template-columns:54px minmax(0,1fr) 150px;gap:13px;align-items:start}
.score{font-size:22px;font-weight:750;text-align:center;padding-top:2px}.title{font-weight:700;color:var(--acc);text-decoration:none}.title:hover{text-decoration:underline}
.company{font-weight:600}.details{font-size:13px;color:var(--mut);margin-top:3px}.why{font-size:13px;margin-top:7px;color:var(--mut)}
.pills{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.pill{font-size:11px;padding:3px 7px;border-radius:5px;background:var(--soft);color:var(--acc)}
.pill.ok{background:transparent;color:var(--ok);padding-left:0}.pill.warn{background:transparent;color:var(--warn);padding-left:0}
.actions{display:grid;gap:7px}.actions select{font-size:12px;padding:7px}.new{font-size:10px;background:var(--acc);color:white;border-radius:4px;padding:2px 5px;margin-left:6px;vertical-align:2px}
.done{opacity:.48}.empty{padding:30px;text-align:center;color:var(--mut);background:var(--card);border:1px dashed var(--line);border-radius:12px}
footer{color:var(--mut);font-size:12px;padding:20px 2px}
@media(max-width:760px){main{padding:14px}.kpis{grid-template-columns:repeat(2,1fr)}.filters{grid-template-columns:1fr 1fr}.filters input{grid-column:1/-1}.job{grid-template-columns:42px minmax(0,1fr)}.actions{grid-column:2;grid-template-columns:1fr 1fr}.resultshead{align-items:flex-start;flex-direction:column}}
</style></head><body>
<header><h1>Adjacent Roles Job Dashboard</h1>
<div class="sub">Implementation, RevOps, Sales Ops, Marketing Ops and related GTM roles</div>
<div class="sub" id="upd"></div></header>
<main>
<section class="kpis">
 <div class="kpi"><strong id="total">0</strong><span>Jobs in current feed</span></div>
 <div class="kpi"><strong id="open">0</strong><span>Not applied / skipped</span></div>
 <div class="kpi"><strong id="applied">0</strong><span>Applications tracked</span></div>
 <div class="kpi"><strong id="newcount">0</strong><span>Added in last 24 hours</span></div>
</section>
<section class="panel">
 <div class="filters">
  <input id="q" placeholder="Search role, company, skills…">
  <select id="family"><option value="all">All role families</option>
   <option value="implementation">Implementation & Systems</option><option value="revops">Revenue Operations</option>
   <option value="salesops">Sales Operations</option><option value="marketingops">Marketing Operations</option>
   <option value="gtm">GTM & Customer Operations</option><option value="analytics">Business / Operations Analytics</option>
  </select>
  <select id="min"><option value="0">Any match score</option><option value="50">50+ score</option><option value="65" selected>65+ score</option><option value="80">80+ score</option></select>
  <select id="stat"><option value="open" selected>Not applied / skipped</option><option value="all">All statuses</option><option value="to">To apply</option><option value="applied">Applied</option><option value="skip">Skipped</option></select>
  <select id="sort"><option value="score">Best match</option><option value="seen">Newest found</option></select>
 </div>
 <div class="rolechips" id="chips">
  <button class="chip active" data-family="all">All roles</button>
  <button class="chip" data-family="implementation">HubSpot / CRM Implementation</button>
  <button class="chip" data-family="revops">Revenue Operations</button>
  <button class="chip" data-family="salesops">Sales Operations</button>
  <button class="chip" data-family="marketingops">Marketing Operations</button>
  <button class="chip" data-family="gtm">GTM / Customer Operations</button>
  <button class="chip" data-family="analytics">Operations Analyst</button>
 </div>
 <div class="checks">
  <label><input type="checkbox" id="direct"> Company career page only</label>
  <label><input type="checkbox" id="fresh"> Added in last 24 hours</label>
  <label><input type="checkbox" id="us" checked> US roles only</label>
 </div>
</section>
<div class="resultshead"><strong id="summary">Loading jobs…</strong><span class="meta">Your status changes are saved in this browser</span></div>
<section class="jobs" id="list"></section>
<footer>Match scores are screening signals, not guarantees. Review each description for required experience, location and seniority. Job history is retained according to KEEP_DAYS in the Python workflow.</footer>
</main>
<script>
const JOBS=__DATA__,UPDATED="__UPDATED__";
let st={};try{st=JSON.parse(localStorage.getItem("jobstatus")||"{}")}catch(e){}
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const safe=u=>/^https?:\/\//i.test(u||"")?u:"#";
const cutoff=new Date(new Date(UPDATED)-864e5);
const families={
 implementation:/hubspot|implementation|onboarding specialist|crm specialist|crm administrator|salesforce administrator|marketing automation|martech|systems specialist|business systems/i,
 revops:/revenue operations|revops|gtm operations|go-to-market operations|commercial operations/i,
 salesops:/sales operations|sales ops|sales enablement operations|salesforce analyst|sales systems/i,
 marketingops:/marketing operations|marketing ops|marketing automation|campaign operations|lifecycle operations|demand generation operations/i,
 gtm:/customer operations|customer success operations|client operations|gtm|business operations|partner operations/i,
 analytics:/operations analyst|business analyst|commercial analyst|sales analyst|revenue analyst|go-to-market analyst/i
};
const familyNames={implementation:"Implementation & Systems",revops:"Revenue Operations",salesops:"Sales Operations",marketingops:"Marketing Operations",gtm:"GTM & Customer Operations",analytics:"Business / Operations Analytics"};
function familyOf(j){
 const t=(j.title||"")+" "+(j.why||"");
 for(const [k,re] of Object.entries(families))if(re.test(t))return k;
 return "other";
}
function render(){
 const q=$("q").value.toLowerCase(),min=+$("min").value,sf=$("stat").value,fa=$("family").value;
 let r=JOBS.filter(j=>{const s=st[j.key]||"",hay=(j.title+" "+j.company+" "+j.location+" "+j.why).toLowerCase();
 if((j.score||0)<min|| (q&&!hay.includes(q)) || (fa!=="all"&&familyOf(j)!==fa))return false;
 if($("us").checked&&j.intl)return false;
 if($("direct").checked&&!j.direct)return false;
 if($("fresh").checked&&new Date(j.first_seen)<cutoff)return false;
 if(sf==="open")return s!=="applied"&&s!=="skip";
 if(sf==="to")return s==="to";if(sf==="applied")return s==="applied";if(sf==="skip")return s==="skip";return true;
 });
 r.sort($("sort").value==="seen"?(a,b)=>b.first_seen.localeCompare(a.first_seen):(a,b)=>(b.score||0)-(a.score||0));
 const applied=JOBS.filter(j=>st[j.key]==="applied").length;
 const open=JOBS.filter(j=>st[j.key]!=="applied"&&st[j.key]!=="skip").length;
 const fresh=JOBS.filter(j=>new Date(j.first_seen)>=cutoff).length;
 $("total").textContent=JOBS.length;$("open").textContent=open;$("applied").textContent=applied;$("newcount").textContent=fresh;
 $("summary").textContent=r.length+" matching jobs";
 $("list").innerHTML=r.map(j=>{const s=st[j.key]||"",fam=familyOf(j),pay=(j.salary_min||j.salary_max)?" · $"+Math.round((j.salary_min||0)/1000)+"K–$"+Math.round((j.salary_max||0)/1000)+"K":"";
 const link=j.direct?'<span class="pill ok">✓ Company career page</span>':'<span class="pill warn">Job board listing</span><a class="pill" target="_blank" rel="noopener" href="'+esc(safe(j.search_url))+'">Find company posting</a>';
 return '<article class="job '+(s==="applied"||s==="skip"?"done":"")+'"><div class="score">'+esc(j.score)+'</div><div><a class="title" target="_blank" rel="noopener" href="'+esc(safe(j.url))+'">'+esc(j.title)+'</a>'+(new Date(j.first_seen)>=cutoff?'<span class="new">NEW</span>':'')+
 '<div class="details"><span class="company">'+esc(j.company)+'</span> · '+esc(j.location)+pay+(j.intl?' · '+esc(j.country||"International"):'')+'</div>'+
 '<div class="pills"><span class="pill">'+esc(familyNames[fam]||"Related role")+'</span>'+link+'</div><div class="why">'+esc(j.why)+'</div></div>'+
 '<div class="actions"><select data-k="'+esc(j.key)+'"><option value="">Set status…</option><option value="to"'+(s==="to"?" selected":"")+'>To apply</option><option value="applied"'+(s==="applied"?" selected":"")+'>Applied</option><option value="skip"'+(s==="skip"?" selected":"")+'>Skip</option></select></div></article>';
 }).join("")||'<div class="empty">No jobs match these filters. Try a lower match score or another role family.</div>';
}
$("upd").textContent="Last updated "+new Date(UPDATED).toLocaleString()+" · refreshes when your GitHub Actions workflow runs";
$("list").addEventListener("change",e=>{const k=e.target.dataset.k;if(!k)return;st[k]=e.target.value;try{localStorage.setItem("jobstatus",JSON.stringify(st))}catch(x){}render();});
["q","family","min","stat","sort","direct","fresh","us"].forEach(i=>$(i).addEventListener("input",render));
$("chips").addEventListener("click",e=>{const b=e.target.closest("button[data-family]");if(!b)return;$("family").value=b.dataset.family;document.querySelectorAll(".chip").forEach(x=>x.classList.toggle("active",x===b));render();});
$("family").addEventListener("change",()=>{document.querySelectorAll(".chip").forEach(x=>x.classList.toggle("active",x.dataset.family===$("family").value));});
render();
</script></body></html>"""


def main():
    now = datetime.now(timezone.utc)
    DOCS.mkdir(exist_ok=True)
    store = json.loads(DATA.read_text()) if DATA.exists() else {}

    raw = b.fetch_remotive() + b.fetch_greenhouse() + b.fetch_lever() + b.fetch_adzuna() + b.fetch_adzuna_intl()
    print(f"Pulled {len(raw)} postings")

    fresh = {}
    for job in raw:
        k = b.job_key(job)
        if k in store or k in fresh:
            continue
        s, reasons = b.score_job(job, now)
        if s is None or s < b.MIN_SCORE:
            continue
        job.update(score=s, why="; ".join(reasons), key=k)
        fresh[k] = job

    top = sorted(fresh.values(), key=lambda j: -j["score"])[:MAX_NEW_PER_RUN]
    b.finalize_links(top)
    for j in top:
        store[j["key"]] = {
            "key": j["key"], "title": j["title"], "company": j["company"],
            "location": j["location"], "url": j["url"], "direct": j["direct"],
            "search_url": j["search_url"], "score": j["score"], "why": j["why"],
            "source": j["source"], "intl": bool(j.get("intl")),
            "country": j.get("country", "US"), "salary_min": j["salary_min"],
            "salary_max": j["salary_max"], "first_seen": now.isoformat(),
            "posted": j["posted"].isoformat() if j["posted"] else None,
        }

    cutoff = (now - timedelta(days=KEEP_DAYS)).isoformat()
    store = {k: v for k, v in store.items() if v["first_seen"] >= cutoff}
    DATA.write_text(json.dumps(store))

    data = json.dumps(list(store.values())).replace("</", "<\\/")
    page = TEMPLATE.replace("__DATA__", data).replace("__UPDATED__", now.isoformat())
    (DOCS / "index.html").write_text(page, encoding="utf-8")
    print(f"Added {len(top)} new jobs; dashboard tracks {len(store)}")


if __name__ == "__main__":
    main()
