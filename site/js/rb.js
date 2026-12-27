'use strict';
const $ = id => document.getElementById(id);
const controls = ['year','cost','metric','min','order'];
const pos = document.body.dataset.position || 'rb';
const receiver = pos !== 'rb';
const volume = receiver ? 'targets' : 'touches';
const label = {wr:'Wide receiver',te:'Tight end',rb:'Running back'}[pos];
const defaults = {year:'',cost:'cash',metric:receiver?'receiving_yards':'scrimmage_yards',min:{wr:'50',te:'30',rb:'100'}[pos],order:'low'};
const units = {receiving_tds:'receiving TD',receiving_first_downs:'first down',receiving_yards_after_catch:'YAC yard',targets:'target',scrimmage_yards:'yard',rushing_yards:'rush yard',receiving_yards:'receiving yard',total_tds:'TD',first_downs:'first down',touches:'touch',receptions:'catch'};
const fmt = n => n == null ? '—' : n.toLocaleString('en-US',{maximumFractionDigits:2});
const usd = n => n == null ? '—' : '$'+fmt(Math.round(n));
const esc = s => String(s ?? '—').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
let data, player='';
function sync(push=false) {
  const u=new URL(location.href);
  for(const k of controls) {
    if($(k).value===defaults[k]) u.searchParams.delete(k);
    else u.searchParams.set(k,$(k).value);
  }
  if(player) u.searchParams.set(pos,player);
  else u.searchParams.delete(pos);
  history[push?'pushState':'replaceState']({},'',u);
}
function restore() {
  const q=new URLSearchParams(location.search);
  for(const k of controls) {
    $(k).value=q.get(k)||defaults[k];
    if(!$(k).value) $(k).value=defaults[k];
  }
  player=q.get(pos)||'';
  $('search').value='';
  draw();
  sync();
  if(player) $('profile').scrollIntoView();
}
function table(headers,rows) {
  return '<div class="scroll"><table><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join('')+
    '</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function detail(r) {
  const history=data.rows.filter(x=>x.id===r.id).reverse();
  const deals=[...(data.deals[r.id]||[])].sort((a,b)=>b.year-a.year);
  const facts=receiver ? {
    'Cash paid':usd(r.cash),'Cap charge':usd(r.cap),'Receiving yards':fmt(r.receiving_yards),
    'Catches / targets':fmt(r.receptions)+' / '+fmt(r.targets),
    'Catch rate':fmt(100*r.receptions/r.targets)+'%',
    'Yards / target':fmt(r.receiving_yards/r.targets),
    'Receiving TDs':fmt(r.receiving_tds),'First downs':fmt(r.receiving_first_downs),
    'Yards after catch':fmt(r.receiving_yards_after_catch),
    'Air yards':fmt(r.receiving_air_yards),'Receiving EPA':fmt(r.receiving_epa),
    'EPA / target':fmt(r.receiving_epa==null?null:r.receiving_epa/r.targets)
  } : {'Cash paid':usd(r.cash),'Cap charge':usd(r.cap),'Rush yards':fmt(r.rushing_yards),
    'Receiving yards':fmt(r.receiving_yards),'Carries':fmt(r.carries),'Catches / targets':fmt(r.receptions)+' / '+fmt(r.targets),
    'Yards / touch':fmt(r.touches?r.scrimmage_yards/r.touches:null),'EPA / opportunity':fmt(r.epa_per_opportunity),
    'First downs':fmt(r.first_downs),'Fumbles lost':fmt(r.fumbles_lost),'Total EPA':fmt(r.total_epa),'Touchdowns':fmt(r.total_tds)};
  $('profile').innerHTML='<div class="row"><h2>'+esc(r.name)+' · '+r.year+'</h2><button id="close">Close ×</button></div>'+
    '<p>'+esc(r.team)+' · '+fmt(r.games)+' games · Pay record: '+esc(r.payer)+'</p><div class="facts">'+
    Object.entries(facts).map(([k,v])=>'<span>'+k+'<b>'+v+'</b></span>').join('')+'</div><h3>Season history</h3>'+
    (receiver ? table(['Year','Team','Cash','Cap','Targets','Rec','Yards','TD','Yds/tgt'],
      history.map(x=>[x.year,x.team,usd(x.cash),usd(x.cap),fmt(x.targets),fmt(x.receptions),fmt(x.receiving_yards),fmt(x.receiving_tds),fmt(x.receiving_yards/x.targets)])) :
    table(['Year','Team','Cash','Cap','Touches','Yards','TD','EPA/opp'],history.map(x=>[x.year,x.team,usd(x.cash),usd(x.cap),fmt(x.touches),fmt(x.scrimmage_yards),fmt(x.total_tds),fmt(x.epa_per_opportunity)])))+
    '<h3>Contract history</h3>'+(deals.length?table(['Signed','Team','Type','Status','Years','Value','Annual avg','Guaranteed'],deals.map(x=>[x.year,x.team,x.kind,x.status,x.years,usd(x.value),usd(x.apy),usd(x.guaranteed)])):'No matched deals.');
  $('close').onclick=()=>{const id=player;player='';draw();sync(true);document.querySelector('[data-player="'+CSS.escape(id)+'"]')?.focus();};
}
function draw(){
  const y=+$('year').value, m=$('metric').value, c=$('cost').value, floor=+$('min').value;
  const all=data.rows.filter(r=>r.year===y);
  const eligible=all.filter(r=>r[volume]>=floor);
  const ranked=eligible.filter(r=>r[c]>0 && r[m]>0).sort((a,b)=>a[c]/a[m]-b[c]/b[m]);
  const sum=k=>ranked.reduce((s,r)=>s+r[k],0);
  const rate=ranked.length?sum(c)/sum(m):null;
  const card=(label,r)=>'<article><small>'+label+'</small><b>'+esc(r?.name)+'</b><span>'+(r?usd(r[c]/r[m])+' / '+units[m]:'—')+'</span></article>';
  $('summary').innerHTML=card('Best bargain',ranked[0])+card('Biggest bag',ranked.at(-1))+
    '<article><small>League rate</small><b>'+usd(rate)+'</b><span>per '+units[m]+'</span></article>';
  $('title').textContent='Cost per '+units[m];
  $('coverage').textContent=ranked.length+' ranked · '+eligible.filter(r=>r[c]>0).length+' of '+eligible.length+' qualifying players with positive cost · '+all.length+' total players';
  if($('order').value==='high') ranked.reverse();
  const query=$('search').value.trim().toLowerCase();
  const list=ranked.concat(eligible.filter(r=>!ranked.includes(r))).map((r,i)=>{
    if(!r.name.toLowerCase().includes(query)) return '';
    const valid=i<ranked.length;
    return '<tr><td>'+(valid?i+1:'—')+'</td><td class="names"><button data-player="'+esc(r.id)+'">'+esc(r.name)+'</button> <span>'+esc(r.team)+'</span><span class="mobile-pay">'+(c==='cash'?'Cash ':'Cap ')+usd(r[c])+'</span></td>'+
      '<td class="extra">'+fmt(m===volume?r.games:r[volume])+'</td><td>'+usd(r[c])+'</td><td>'+fmt(r[m])+'</td><td>'+(valid?usd(r[c]/r[m]):'—')+'</td></tr>';
  }).join('');
  const heading={targets:'Targets',receiving_tds:'TDs',receiving_first_downs:'1st downs',receiving_yards_after_catch:'YAC',scrimmage_yards:'Yds',rushing_yards:'Rush yds',receiving_yards:'Rec yds',total_tds:'TDs',first_downs:'1st downs',touches:'Touches',receptions:'Rec'}[m];
  $('board').innerHTML=list?'<table><thead><tr><th>#</th><th class="names">'+label+'</th><th class="extra">'+(m===volume?'Games':receiver?'Targets':'Touches')+'</th><th>'+ (c==='cash'?'Cash':'Cap')+'</th><th>'+heading+'</th><th>$/unit</th></tr></thead><tbody>'+list+'</tbody></table>':'No matches. Try fewer '+volume+' or another season.';
  const selected=all.find(r=>r.id===player);
  $('profile').hidden=!selected;
  if(selected) detail(selected); else player='';
}
async function start(){
  if(window.POSITION_DATA) data=window.POSITION_DATA;
  else {
    const res=await fetch('data/'+pos+'.json');
    if(!res.ok) throw Error(res.status);
    data=await res.json();
  }
  for(const y of [...new Set(data.rows.map(r=>r.year))].reverse()) $('year').add(new Option(y,y));
  defaults.year = String(Math.max(...data.rows.map(r=>r.year)));
  $('filters').onsubmit=e=>e.preventDefault();
  $('search').oninput=draw;
  controls.forEach(k=>$(k).onchange=()=>{draw();sync();});
  $('board').onclick=e=>{
    const b=e.target.closest('[data-player]');
    if(!b) return;
    player=b.dataset.player;draw();sync(true);$('close').focus();$('profile').scrollIntoView();
  };
  window.onpopstate=restore;
  restore();
}
start().catch(e=>{$('coverage').textContent=label+' data unavailable. Reload to retry.';console.error(e);});
