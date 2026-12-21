"""The owner's phone remote: one small page served by the owner's Roxxe on the office Wi-Fi (team.py, /phone).

Paired once with a 6-digit code made on the computer (My Company > Your phone). It shows the team, announcements with
who has read them, and the team chat, and lets the owner post announcements, messages and nudges.
"""

PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="theme-color" content="#0e0e12">
<title>Roxxe Team</title>
<style>
:root{--bg:#0e0e12;--card:#18181f;--line:#2a2a35;--text:#f2f1f6;--muted:#9b99a8;--accent:#8b7bff;--ok:#3ccf8e;--warn:#f0b44c;--bad:#ff6b6b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.45 -apple-system,system-ui,sans-serif;padding-bottom:80px}
header{position:sticky;top:0;background:rgba(14,14,18,.92);backdrop-filter:blur(12px);padding:calc(env(safe-area-inset-top) + 14px) 18px 12px;border-bottom:1px solid var(--line);z-index:2}
header b{font-size:19px}header small{display:block;color:var(--muted)}
main{padding:14px}.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;margin-bottom:12px}
h3{margin:0 0 8px;font-size:15px}.muted{color:var(--muted);font-size:14px}
textarea,input{width:100%;background:#111118;border:1px solid var(--line);color:var(--text);border-radius:12px;padding:12px;font:inherit}
textarea{min-height:90px}button{background:var(--accent);color:#fff;border:0;border-radius:12px;padding:12px 16px;font:600 15px inherit;width:100%;margin-top:8px}
button.ghost{background:transparent;border:1px solid var(--line);color:var(--text)}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:9px 0;border-bottom:1px solid var(--line)}.row:last-child{border:0}
.pill{font-size:12px;padding:3px 9px;border-radius:99px;background:#26262f;white-space:nowrap}.s-licensed{background:rgba(60,207,142,.18);color:var(--ok)}
.s-expiring,.s-test{background:rgba(240,180,76,.18);color:var(--warn)}.s-expired,.s-not_started{background:rgba(255,107,107,.15);color:var(--bad)}
.msg{padding:8px 0;border-bottom:1px solid var(--line)}.msg:last-child{border:0}.msg b{font-size:14px}.msg .t{white-space:pre-wrap}
nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:rgba(14,14,18,.96);border-top:1px solid var(--line);padding:8px 8px calc(env(safe-area-inset-bottom) + 8px)}
nav a{flex:1;text-align:center;color:var(--muted);text-decoration:none;font-size:13px;padding:6px}nav a.on{color:var(--text);font-weight:600}
label.chk{display:flex;gap:8px;align-items:center;margin-top:8px;color:var(--muted);font-size:14px}label.chk input{width:auto}
.err{color:var(--bad);font-size:14px;margin-top:8px}.big{font-size:34px;font-weight:700;letter-spacing:.2em;text-align:center}
</style></head><body>
<header><b id="co">Roxxe Team</b><small id="sub">Your team, from your phone</small></header>
<main id="main"></main>
<nav id="nav" hidden><a data-t="team" class="on">Team</a><a data-t="ann">Announce</a><a data-t="chat">Chat</a></nav>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let token=localStorage.getItem("roxxe_phone"), tab="team", data=null, timer=null;
async function call(path, body){const r=await fetch(path,{method:"POST",headers:{"content-type":"application/json",...(token?{authorization:"Bearer "+token}:{})},body:JSON.stringify(body||{})});
  const j=await r.json().catch(()=>({}));if(r.status===403&&path==="/phone/api"){localStorage.removeItem("roxxe_phone");token=null;pair();throw new Error("unpaired")}
  if(!r.ok)throw new Error(j.detail||"That didn't work.");return j}
function pair(){ $("#nav").hidden=true; clearInterval(timer);
  $("#main").innerHTML=`<div class="card"><h3>Connect this phone</h3><p class="muted">On your computer, open Roxxe → <b>My Company</b> → <b>Your phone</b>, then type the 6-digit code here.</p>
  <input id="pin" inputmode="numeric" maxlength="6" placeholder="123456" autocomplete="one-time-code"><button id="go">Connect</button><div class="err" id="err"></div></div>`;
  $("#go").onclick=async()=>{try{const j=await call("/phone/pair",{pin:$("#pin").value,label:navigator.platform||"Phone"});token=j.token;localStorage.setItem("roxxe_phone",token);start()}catch(e){$("#err").textContent=e.message}}}
async function load(){try{data=await call("/phone/api",{action:"view"});$("#co").textContent=data.company_name||"Roxxe Team";render()}catch(e){if(e.message!=="unpaired")$("#sub").textContent="Can't reach your Roxxe. Are you on the office Wi-Fi?"}}
function render(){ $("#sub").textContent="Your team, from your phone";
  document.querySelectorAll("nav a").forEach(a=>a.classList.toggle("on",a.dataset.t===tab));
  if(tab==="team"){const j=data.journey; $("#main").innerHTML=`<div class="card"><h3>${j.certified?"AI-Certified Business ✓":`${j.licensed} of ${j.people} licensed`}</h3>
   ${data.team.map(p=>`<div class="row"><div>${esc(p.name)}<div class="muted">${esc(p.job_role)}</div></div><span class="pill s-${p.status}">${esc(p.status_words)}</span></div>`).join("")}</div>
   <div class="card"><h3>Nudge</h3><p class="muted">Remind everyone who isn't licensed yet to finish their AI License.</p><button class="ghost" id="nudge">Send a friendly nudge</button></div>`;
   $("#nudge").onclick=async()=>{const r=await call("/phone/api",{action:"nudge"});alert(r.nudged?`Nudged ${r.nudged} ${r.nudged===1?"person":"people"}.`:"Everyone is licensed!")};}
  if(tab==="ann"){const anns=data.msgs.filter(m=>m.kind==="announce").reverse();
   $("#main").innerHTML=`<div class="card"><h3>New announcement</h3><textarea id="t" placeholder="The shop closes at 3pm on Friday."></textarea>
   <label class="chk"><input type="checkbox" id="imp"> Important (everyone must read it)</label><button id="send">Send to everyone</button></div>
   ${anns.map(m=>`<div class="card"><div class="t">${esc(m.text)}</div><p class="muted">${new Date(m.ts*1000).toLocaleString()} · read by ${m.read_by.length}${m.not_read.length?` · not yet: ${esc(m.not_read.join(", "))}`:" · everyone ✓"}</p></div>`).join("")}`;
   $("#send").onclick=async()=>{const t=$("#t").value.trim();if(!t)return;await call("/phone/api",{action:"announce",text:t,important:$("#imp").checked});await load()};}
  if(tab==="chat"){const msgs=data.msgs.filter(m=>m.ch==="general"||m.ch==="help"||m.ch==="wins").slice(-50).reverse();
   $("#main").innerHTML=`<div class="card"><textarea id="t" placeholder="Message #general"></textarea><button id="send">Send to #general</button></div>
   <div class="card">${msgs.map(m=>`<div class="msg"><b>${esc(m.name)}</b> <span class="muted">#${esc(m.ch)}</span><div class="t">${m.kind==="shoutout"?"🎉 "+esc(m.to_name)+": ":""}${esc(m.text)}</div></div>`).join("")||'<p class="muted">No messages yet.</p>'}</div>`;
   $("#send").onclick=async()=>{const t=$("#t").value.trim();if(!t)return;await call("/phone/api",{action:"post",ch:"general",text:t});await load()};}}
document.querySelectorAll("nav a").forEach(a=>a.onclick=()=>{tab=a.dataset.t;render()});
function start(){ $("#nav").hidden=false; load(); clearInterval(timer); timer=setInterval(()=>{if(!document.querySelector("textarea:focus"))load()},8000)}
token?start():pair();
</script></body></html>"""
