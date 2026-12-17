const BASE='https://dialogueos.github.io/oneroof/';
const NOTICE='If you choose to request contact through the current site, it prepares a draft in your email app. Review it and press Send yourself. Preparing a draft does not submit the request.';
const ALLOWED = new Map([
 ['doe-energy','https://www.energy.gov/cmei/femp/home-energy-checklist'],
 ['epa-leaks','https://www.epa.gov/watersense/fix-leak-week'],
 ['epa-monitor','https://www.epa.gov/watersense/leak-detection-and-flow-monitoring-devices']
]);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function onlyOnce(text,needle,replacement){if(text.split(needle).length!==2)throw Error('Unexpected source structure: '+needle);return text.replace(needle,replacement);}
function validate(queue,sources,existing){
 const unique=new Set(),titles=new Set();
 for(const a of queue){
  if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(a.slug)||a.slug.length>80||unique.has(a.slug)||existing.has(a.slug))throw Error('Invalid or duplicate slug');
  if(typeof a.title!=='string'||a.title.length<20||a.title.length>95||titles.has(a.title.toLowerCase()))throw Error('Invalid or duplicate title');
  if(typeof a.description!=='string'||a.description.length<40||a.description.length>160)throw Error('Invalid meta description');
  if(!['Home services','Commercial-residential','Residential','Process & trust'].includes(a.category)||!['reviewed','draft'].includes(a.reviewStatus)||!/^\d{4}-\d{2}-\d{2}$/.test(a.date)||Number.isNaN(Date.parse(a.date))||new Date(a.date).toISOString().slice(0,10)!==a.date)throw Error('Invalid schedule metadata');
  if(!Array.isArray(a.paragraphs)||a.paragraphs.length<3||a.paragraphs.join(' ').split(/\s+/).length<100||a.paragraphs.some(p=>typeof p!=='string'||/[<>]|—/.test(p)))throw Error('Unsafe or incomplete original content');
  if(!sources[a.source]||ALLOWED.get(a.source)!==sources[a.source].url||!Array.isArray(sources[a.source].markers)||sources[a.source].markers.length<2)throw Error('Unapproved source');
  unique.add(a.slug);titles.add(a.title.toLowerCase());
 }
}
function normalize(s){return s.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,' ').replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi,' ').replace(/<[^>]+>/g,' ').replace(/\s+/g,' ').toLowerCase();}
async function checkSource(source,fetcher=fetch){
 const response=await fetcher(source.url,{redirect:'error',signal:AbortSignal.timeout(12000),headers:{'User-Agent':'ONE-ROOF-Editorial-Source-Check/1.0'}});
 if(!response.ok||response.url!==source.url||!response.headers.get('content-type')?.includes('text/html'))throw Error('Source unavailable or redirected: '+source.url);
 const reader=response.body.getReader();let total=0,content='';const dec=new TextDecoder();
 try{for(;;){let x=await reader.read();if(x.done)break;total+=x.value.byteLength;if(total>2000000)throw Error('Source exceeds limit');content+=dec.decode(x.value,{stream:true});}content+=dec.decode();}finally{await reader.cancel().catch(()=>{});}
 const text=normalize(content);
 if(!source.markers.every(x=>text.includes(x.toLowerCase())))throw Error('Source markers changed: '+source.url);
 return {url:source.url,checked:true};
}
function page(a,source,style){
 const path='guides/'+a.slug+'/';
 return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(a.title)+' | ONE ROOF</title><meta name="description" content="'+esc(a.description)+'"><link rel="canonical" href="'+BASE+path+'"><meta property="og:title" content="'+esc(a.title)+'"><meta property="og:description" content="'+esc(a.description)+'"><meta property="og:type" content="article"><meta property="og:url" content="'+BASE+path+'"><style>'+style+'</style></head><body><header><nav aria-label="Main"><a href="../../">ONE ROOF</a> · <a href="../">Guides</a></nav></header><main><h1>'+esc(a.title)+'</h1><article><p>'+esc(a.category)+'</p><p><strong>'+esc(a.description)+'</strong></p>'+a.paragraphs.map(p=>'<p>'+esc(p)+'</p>').join('')+'<p>Source: <a href="'+esc(source.url)+'">'+esc(source.name)+'</a>.</p></article><p><a href="../../#review">Explore your property options and prepare an email request</a></p></main><footer>ONE ROOF by TaylorD Solutions LLC. Educational only; not legal, tax, financial or valuation advice. Examples are illustrations, not offers or guarantees. Service and market availability depend on verified provider capacity and approvals. '+NOTICE+'</footer></body></html>';
}
function build({queue,sources,existing,hub,sitemap,today,enabled}){
 validate(queue,sources,existing);
 if(!enabled)return {files:{},selected:[],state:'disabled'};
 if(!/^\d{4}-\d{2}-\d{2}$/.test(today))throw Error('Invalid date');
 const selected=queue.filter(a=>a.reviewStatus==='reviewed'&&a.date<=today).sort((a,b)=>a.date.localeCompare(b.date)||a.slug.localeCompare(b.slug));
 const css=hub.match(/<style>([\s\S]*?)<\/style>/)?.[1];if(!css)throw Error('Missing original guide stylesheet');
 if(!selected.length)return {files:{},selected,state:'no due content'};
 const files={};
 for(const a of selected){const f='guides/'+a.slug+'/index.html';files[f]=page(a,sources[a.source],css);}
 const section='<section><h2>New guides</h2><ul>'+selected.map(a=>'<li><a href="'+a.slug+'/">'+esc(a.title)+'</a><br>'+esc(a.description)+'</li>').join('')+'</ul></section>';
 files['guides/index.html']=onlyOnce(hub,'</main>',section+'</main>');
 files['sitemap.xml']=onlyOnce(sitemap,'</urlset>',selected.map(a=>'<url><loc>'+BASE+'guides/'+a.slug+'/</loc></url>').join('\n')+'</urlset>');
 const locs=[...files['sitemap.xml'].matchAll(/<loc>([^<]+)<\/loc>/g)].map(m=>m[1]);
 if(locs.length!==new Set(locs).size)throw Error('Duplicate sitemap URL');
 for(const a of selected){let p=files['guides/'+a.slug+'/index.html'];if((p.match(/<h1>/g)||[]).length!==1||!p.includes('<link rel="canonical" href="'+BASE+'guides/'+a.slug+'/">')||!p.includes(NOTICE))throw Error('Page validation failed');}
 return {files,selected,state:'candidate built'};
}

import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const queue=JSON.parse(fs.readFileSync('content-automation/queue.json','utf8'));
const sources=JSON.parse(fs.readFileSync('content-automation/sources.json','utf8'));
const hub=fs.readFileSync('guides/index.html','utf8');
const sitemap=fs.readFileSync('sitemap.xml','utf8');
const existing=new Set(fs.readdirSync('guides',{withFileTypes:true}).filter(x=>x.isDirectory()).map(x=>x.name));
const ctx={queue,sources,existing,hub,sitemap,today:new Date().toISOString().slice(0,10),enabled:true};
async function test(){
 const x={...ctx,today:'2099-12-31'};
 assert.equal(build(x).selected.length,queue.filter(a=>a.reviewStatus==='reviewed').length);
 assert.equal(build({...x,enabled:false}).selected.length,0);
 assert.equal(build({...x,today:'2000-01-01'}).selected.length,0);
 assert.equal(build({...x,queue:queue.map(a=>({...a,reviewStatus:'draft'}))}).selected.length,0);
 for(const q of [[...queue,queue[0]],[{...queue[0],slug:'../x'}],[{...queue[0],date:'2026-02-31'}],[{...queue[0],paragraphs:['<script>',...queue[0].paragraphs]}]])assert.throws(()=>build({...x,queue:q}));
 assert.throws(()=>build({...x,sources:{...sources,[queue[0].source]:{...sources[queue[0].source],url:'https://example.com'}}}));
 assert.throws(()=>build({...x,existing:new Set([queue[0].slug])}));
 assert.throws(()=>build({...x,sitemap:sitemap.replace('</urlset>','<url><loc>'+BASE+'guides/'+queue[0].slug+'/</loc></url></urlset>')}));
 const fixture=source=>new Response('<html>'+source.markers.join(' ')+'</html>',{headers:{'content-type':'text/html'}});
 const good=async url=>{let r=fixture(sources[queue[0].source]);Object.defineProperty(r,'url',{value:url});return r;};
 assert.equal((await checkSource(sources[queue[0].source],good)).checked,true);
 await assert.rejects(checkSource(sources[queue[0].source],async()=>new Response('no',{status:404})));
 await assert.rejects(checkSource(sources[queue[0].source],async url=>{let r=new Response('<html>irrelevant</html>',{headers:{'content-type':'text/html'}});Object.defineProperty(r,'url',{value:url});return r;}));
 console.log('PASS: 14 source, schedule, dedupe and validation checks');
}
async function main(){
 await test();
 if(process.argv.includes('--test'))return;
 const dry=process.argv.includes('--dry-run');
 const preview=process.argv.includes('--preview-build')||process.argv.includes('--preview-all');
 const previewAll=process.argv.includes('--preview-all');
 // Kill switch controls publishing, not an explicitly requested dry-run.
 if(!dry&&!preview&&process.env.ONE_ROOF_AUTO_PUBLISH!=='true'){console.log('Publication disabled; no files produced');return;}
 const candidate=build({...ctx,today:dry||previewAll?'2099-12-31':preview?'2000-01-01':ctx.today});
 const checked=[];
 for(const id of new Set(candidate.selected.map(a=>a.source)))checked.push(await checkSource(sources[id]));
 const summary={checkedAt:new Date().toISOString(),mode:dry?'dry-run':preview?'preview-build':'build',sourceChecks:checked,selected:candidate.selected.map(a=>a.slug),status:candidate.state};
 console.log(JSON.stringify(summary,null,2));
 if(dry)return;
 const out=path.resolve(previewAll?'_preview_full_site':preview?'_preview_site':'_site');
 if(fs.existsSync(out))throw Error('Refusing to overwrite existing site output');
 // Exact approved public files only. No launch folder, internal assets, repo metadata or drafts.
 const publicFiles=[
  "index.html",
  "icon.svg",
  "one-roof-logo.png",
  "text.html",
  "sitemap.xml",
  "guides/5-to-40-units/index.html",
  "guides/consent-privacy/index.html",
  "guides/first-questions-apartment/index.html",
  "guides/hardscape-bids/index.html",
  "guides/improvement-or-sale/index.html",
  "guides/index.html",
  "guides/landscaping-curb-appeal/index.html",
  "guides/licensed-partner/index.html",
  "guides/mixed-use-hotel/index.html",
  "guides/operating-costs/index.html",
  "guides/opportunity-architect/index.html",
  "guides/provider-appointments/index.html",
  "guides/sell-house/index.html",
  "guides/sell-vs-renovate/index.html",
  "guides/solar-payback/index.html",
  "guides/twenty-five-units/index.html",
  "guides/undecided/index.html"
];
 function listFiles(dir,prefix=''){const all=[];for(const ent of fs.readdirSync(dir,{withFileTypes:true})){const rel=prefix+ent.name;if(ent.isSymbolicLink())throw Error('Symlink refused in approved guide tree');if(ent.isDirectory())all.push(...listFiles(path.join(dir,ent.name),rel+'/'));else if(ent.isFile())all.push(rel);else throw Error('Unsupported file');}return all.sort();}
 const guidesExpected=publicFiles.filter(p=>p.startsWith('guides/')).map(p=>p.slice(7)).sort();
 if(JSON.stringify(listFiles('guides'))!==JSON.stringify(guidesExpected))throw Error('Unexpected or missing file under guides; review explicit approved file list');
 for(const p of publicFiles){const parts=p.split('/');for(let i=1;i<=parts.length;i++)if(fs.lstatSync(parts.slice(0,i).join('/')).isSymbolicLink())throw Error('Symlink refused');if(!fs.lstatSync(p).isFile())throw Error('Expected standard public file');}
 fs.mkdirSync(out);
 for(const p of publicFiles){let target=path.join(out,p);fs.mkdirSync(path.dirname(target),{recursive:true});fs.copyFileSync(p,target);}
 for(const [p,body] of Object.entries(candidate.files)){if(!p.startsWith('guides/')&&p!=='sitemap.xml')throw Error('Candidate output outside approved guide paths');let loc=path.join(out,p);fs.mkdirSync(path.dirname(loc),{recursive:true});fs.writeFileSync(loc,body);}
 fs.writeFileSync(path.join(out,'.nojekyll'),'');
 const expected=[...new Set([...publicFiles,...Object.keys(candidate.files),'.nojekyll'])].sort();
 if(JSON.stringify(listFiles(out))!==JSON.stringify(expected))throw Error('Unexpected staged file');
 for(const p of expected.filter(p=>p.endsWith('.html'))){const body=fs.readFileSync(path.join(out,p),'utf8');if(/Team Workspace|funnel|localStorage|sessionStorage|SOP-|FD-106|netlify/i.test(body))throw Error('Public privacy marker rejected in '+p);}
 console.log('Exact staged artifact verified: '+expected.length+' public files; all HTML passed privacy-marker check');
 if(fs.readFileSync(path.join(out,'index.html'),'utf8')!==fs.readFileSync('index.html','utf8'))throw Error('Homepage modified');
 console.log('Staged approved content without changing homepage, original guides, forms, assets or settings.');
}
main().catch(e=>{console.error('CLOSED:',e.message);process.exitCode=1;});
