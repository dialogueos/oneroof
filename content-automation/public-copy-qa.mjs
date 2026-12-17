import fs from 'node:fs';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
const baseline='38d7a53d80ddfdb694b67483239e4cf3a296fd08';
const files=execFileSync('git',['ls-tree','-r','--name-only',baseline],{encoding:'utf8'}).trim().split('\n').filter(p=>p==='index.html'||p==='text.html'||p==='sitemap.xml'||p==='icon.svg'||p==='one-roof-logo.png'||p.startsWith('guides/'));
assert.equal(files.length,22);
for(const name of files){
 const original=execFileSync('git',['show',baseline+':'+name],{maxBuffer:4000000});
 const current=fs.readFileSync(name);
 assert(original.equals(current),'Reviewed customer-facing source changed: '+name);
 if(name.endsWith('.html'))assert(!/Team Workspace|funnel|localStorage|sessionStorage|SOP-|FD-106|netlify/i.test(current.toString()),'Public privacy marker');
 if(name==='index.html'||name==='text.html')new Function(current.toString().match(/<script>([\s\S]*?)<\/script>/)[1]);
}
console.log('PASS: all 22 reviewed public baseline files byte-identical and HTML privacy-marker gate passed');
