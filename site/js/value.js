'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '—').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const money = n => n == null ? '—' : '$'+n.toLocaleString('en-US');
const short = n => n == null ? '—' : '$'+(n/1e6).toFixed(2)+'M';
const gap = n => n == null ? '—' : '<strong class="'+(n<0?'loss':'gain')+'">'+(n>0?'+':'')+n.toFixed(1)+'</strong>';
const pct = n => n == null ? '—' : n.toFixed(1)+'<meter min="0" max="100" value="'+n+'"></meter>';
const units = {QB:'attempts',RB:'touches',WR:'targets',TE:'targets'};
let data, selected;
function draw(){
  const year=+$('year').value, cost=$('cost').value, sort=$('sort').value;
  const rank=r=>r[cost+'_rank'];
  const season=data.filter(r=>r.year===year);
  const scored=season.filter(rank).sort((a,b)=>rank(b).gap-rank(a).gap || a.name.localeCompare(b.name));
  $('leaders').innerHTML=Object.keys(units).map(pos=>{
    const r=scored.find(x=>x.pos===pos);
    return r ? '<button data-id="'+esc(r.id)+'"><small>'+pos+' · BEST VALUE</small><b>'+esc(r.name)+'</b>'+
      gap(rank(r).gap)+' <span>· '+short(r[cost])+'</span></button>' : '';
  }).join('');
  const query=$('search').value.trim().toLowerCase();
  const rows=scored.filter(r=>(!$('pos').value||r.pos===$('pos').value) &&
    (r.name+' '+r.team).toLowerCase().includes(query));
  if(sort==='worst') rows.reverse();
  if(sort==='price') rows.sort((a,b)=>b[cost]-a[cost]);
  if(sort==='output') rows.sort((a,b)=>rank(b).output-rank(a).output);
  $('coverage').textContent=rows.length+' shown · '+scored.length+' of '+season.length+' workload qualifiers scored · Leaders above show all positions';
  $('board').innerHTML=rows.length?'<table><thead><tr><th>#</th><th class="names">Player</th><th>'+
    (cost==='cash'?'Cash':'Cap')+'</th><th class="extra">EPA</th><th class="extra">Production pct.</th><th class="extra">Cost pct.</th><th>Gap</th></tr></thead><tbody>'+
    rows.map((r,i)=>'<tr><td>'+(i+1)+'</td><td class="names"><button data-id="'+esc(r.id)+'">'+esc(r.name)+'</button><span>'+
      r.pos+' · '+esc(r.team)+'</span></td><td>'+short(r[cost])+'</td><td class="extra">'+r.epa.toFixed(1)+'</td><td class="extra">'+
      pct(rank(r).output)+'</td><td class="extra">'+pct(rank(r).price)+'</td><td>'+gap(rank(r).gap)+'</td></tr>').join('')+
    '</tbody></table>':'No matching players. Try another position or search.';
  const r=scored.find(x=>x.id===selected);
  $('profile').hidden=!r;
  if(!r) return;
  const history=data.filter(x=>x.id===selected).sort((a,b)=>b.year-a.year);
  $('profile').innerHTML='<div class="row"><h2>'+esc(r.name)+' · '+year+'</h2><button id="close">Close ×</button></div>'+
    '<p>'+r.pos+' · '+esc(r.team)+' · '+r.volume+' '+units[r.pos]+' · '+r.epa.toFixed(2)+' EPA · '+scored.filter(x=>x.pos===r.pos).length+' players in peer group</p>'+
    '<div class="facts"><span>Cash paid<b>'+money(r.cash)+'</b></span><span>Cap charge<b>'+money(r.cap)+'</b></span>'+
    '<span>Production percentile<b>'+pct(rank(r).output)+'</b></span><span>Cost percentile<b>'+pct(rank(r).price)+'</b></span></div>'+
    '<h3>Qualifying seasons</h3><div class="scroll"><table><thead><tr><th>Year</th><th>Team</th><th>EPA</th><th>'+
    (cost==='cash'?'Cash':'Cap')+'</th><th>Gap</th></tr></thead><tbody>'+history.map(x=>'<tr><td>'+x.year+'</td><td>'+esc(x.team)+
    '</td><td>'+(x.epa?.toFixed(1)??'—')+'</td><td>'+short(x[cost])+'</td><td>'+gap(rank(x)?.gap)+'</td></tr>').join('')+'</tbody></table></div>';
  $('close').onclick=()=>{selected=null;draw();$('search').focus();};
}
async function start(){
  data=window.POSITION_DATA || await (await fetch('data/value.json')).json();
  for(const y of [...new Set(data.map(r=>r.year))].sort((a,b)=>b-a)) $('year').add(new Option(y,y));
  $('filters').onsubmit=e=>e.preventDefault();
  for(const k of ['year','cost','sort','pos','search']){
    $(k).oninput=()=>{if(k!=='cost' && k!=='sort') selected=null;draw();};
  }
  $('board').onclick=$('leaders').onclick=e=>{
    const button=e.target.closest('[data-id]');
    if(!button) return;
    selected=button.dataset.id;draw();$('close').focus();$('profile').scrollIntoView();
  };
  draw();
}
start().catch(e=>{$('coverage').textContent='Season data unavailable. Reload to retry.';console.error(e);});
