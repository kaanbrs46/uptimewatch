const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const node = document.createElement(tag); node.textContent = text; if(cls) node.className=cls; return node; };
async function api(path, options={}) { const res=await fetch('/api'+path,options); const data=await res.json(); if(!res.ok) throw new Error(typeof data.detail==='string'?data.detail:'Request failed'); return data; }
function notice(message=''){ $('notice').textContent=message; }
function button(label, action, secondary=false){ const b=el('button',label,secondary?'secondary':''); b.onclick=async()=>{b.disabled=true;try{notice();await action();}catch(e){notice(e.message);}finally{b.disabled=false;}};return b; }
async function load(){ const data=await api('/monitors'); $('total').textContent=data.length;$('up').textContent=data.filter(x=>x.status==='up').length;$('down').textContent=data.filter(x=>x.status==='down').length;$('monitors').replaceChildren(); if(!data.length) $('monitors').append(el('p','No monitors yet. Add a public URL to get started.')); for(const m of data){ const row=el('div','','service'), info=el('div',''), actions=el('div','','actions'); info.append(el('strong',m.name),el('p',m.url),el('span',`${m.status||'pending'} · ${m.latency_ms??'—'} ms · ${m.uptime_percent??'—'}% successful checks`,'status '+(m.status||''))); actions.append(button('Check now',async()=>{await api(`/monitors/${m.id}/check`,{method:'POST'});await load();await showHistory(m);await loadNotifications();}),button('History',()=>showHistory(m),true),button('Delete',async()=>{if(confirm('Delete this monitor and its history?')){await api(`/monitors/${m.id}`,{method:'DELETE'});$('history-title').textContent='Check history';drawLatency([]);$('history').textContent='Select a service to view its history.';await load();}},true));row.append(info,actions);$('monitors').append(row); } }
async function showHistory(m){const data=await api(`/monitors/${m.id}/checks`);drawLatency(data);$('history-title').textContent=`Check history — ${m.name}`;$('history').replaceChildren();if(!data.length)$('history').append(el('p','No checks recorded.'));for(const c of data){$('history').append(el('div',`${new Date(c.checked_at).toLocaleString()} · ${c.status.toUpperCase()} · HTTP ${c.status_code??'—'} · ${c.latency_ms} ms${c.error?' · '+c.error:''}`,'history-row'));}}
$('add').onsubmit=async e=>{e.preventDefault();const form=e.currentTarget;const b=form.querySelector('button');b.disabled=true;try{const data=Object.fromEntries(new FormData(form));await api('/monitors',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});form.reset();notice('Monitor added.');await load();}catch(err){notice(err.message);}finally{b.disabled=false;}};
function drawLatency(checks) {
 const canvas = $('latency');
 canvas.hidden = checks.length === 0;
 if (canvas.hidden) return;
 const context = canvas.getContext('2d');
 const values = checks.map(check => check.latency_ms).reverse();
 const max = Math.max(1, ...values);
 const width = canvas.width, height = canvas.height;
 context.clearRect(0, 0, width, height);
 context.font = '14px sans-serif';
 context.fillStyle = '#7085a0';
 context.fillText(max + ' ms', 5, 18);
 context.fillText('0 ms', 5, height - 5);
 context.strokeStyle = '#208c78'; context.lineWidth = 2;
 context.beginPath();
 values.forEach((value, i) => {
  const x = 65 + i * (width - 75) / Math.max(1, values.length - 1);
  const y = height - 12 - value * (height - 28) / max;
  if (i === 0) context.moveTo(x,y); else context.lineTo(x,y);
  context.fillRect(x - 2, y - 2, 4, 4);
 });
 context.stroke();
}
async function loadNotifications() {
 const records = await api('/notifications');
 $('notifications').replaceChildren();
 if (!records.length) $('notifications').append(el('p', 'No new alerts.'));
 for (const record of records) {
  const row = el('div', '', 'history-row');
  row.append(el('span', record.name + (record.status === 'up' ? ' recovered' : ' is down')),
   button('Dismiss', async () => {
    await api('/notifications/' + record.id + '/acknowledge', {method:'POST'});
    await loadNotifications();
   }, true));
  $('notifications').append(row);
 }
}
Promise.all([load(), loadNotifications()]).catch(e=>notice(e.message));
setInterval(() => Promise.all([load(), loadNotifications()]).catch(e=>notice(e.message)), 30000);
