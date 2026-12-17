import fs from 'node:fs';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
const baseline='86fb72d34effb9b70c90e2ee5e9b11debb213175';
const attributes=s=>[...s.matchAll(/(?:href|src|onclick|onsubmit|oninput|onchange)="[^"]*"/g)].map(x=>x[0]);
for(const name of ['index.html','text.html']){
 const original=execFileSync('git',['show',baseline+':'+name],{encoding:'utf8',maxBuffer:2000000});
 const current=fs.readFileSync(name,'utf8');
 assert.deepEqual(attributes(current),attributes(original),'Existing destinations and event-handler attributes changed');
 assert.equal(current.match(/<style>[\s\S]*?<\/style>/)[0],original.match(/<style>[\s\S]*?<\/style>/)[0],'Existing CSS changed');
 new Function(current.match(/<script>([\s\S]*?)<\/script>/)[1]);
 if(name==='index.html'){
  assert.equal(current.match(/ONE_ROOF_LEAD_EMAIL = '[^']+'/)[0],original.match(/ONE_ROOF_LEAD_EMAIL = '[^']+'/)[0]);
  for(const phrase of ['its own funnel manager subagent','lead them to share their information','Your request is sent to ONE ROOF','Send my request (local dry run)','A person is always available'])assert(!current.includes(phrase),phrase);
  assert(current.includes('Email request draft ready. Not sent.'));
  assert(current.includes('No appointment is booked by chatting here.'));
  assert(current.includes('consent.checked = false'));
 } else {
  assert(current.includes('Response timing is not guaranteed.'));
  assert(!current.includes('We reply manually during'));
 }
}
console.log('PASS: existing CSS, 198 combined attributes, scripts, contact destination, draft and consent language');
