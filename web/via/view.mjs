import {names,period,asNumber,compare,links,rowsCSV} from './model.mjs';

const $=key=>document.getElementById(key);
const format=n=>n===null?'—':n.toLocaleString('en-CA',{maximumFractionDigits:1});
const signed=n=>(n>0?'+':n<0?'−':'')+format(Math.abs(n));
const node=(tag,text='',className='')=>{
  const el=document.createElement(tag); el.textContent=text;
  if(className)el.className=className;
  return el;
};
const set=(key,val)=>{$(key).textContent=val;};
const search=new URLSearchParams(location.search);
let status,bundle,snapshot,revision=0;
function options(id,entries,pick){
  $(id).replaceChildren(...entries.map(([v,t])=>new Option(t,String(v))));
  if(entries.some(([v])=>String(v)===String(pick)))$(id).value=String(pick);
}
async function data(url) {
  const res=await fetch(url);
  if(!res.ok)throw Error('missing data');
  return res.json();
}
const current=()=>bundle.rows.find(r=>r.year===Number($('year').value)&&r.q===Number($('q').value));
function chooseQuarter(q,y,vs) {
  const qs=[...new Set(bundle.rows.map(r=>r.q))].sort();
  options('q',qs.map(v=>[v,'Q'+v+' · '+names[v]]),q);
  const years=bundle.rows.filter(r=>r.q===Number($('q').value)).map(r=>r.year).reverse();
  options('year',years.map(v=>[v,v]),y);
  const comparisons=years.filter(v=>v!==Number($('year').value));
  options('vs',comparisons.map(v=>[v,v]),comparisons.includes(Number(vs))?vs:Number($('year').value)-1);
  render();
}
function selectYear(target) {
  const v=target===$('vs').value?$('year').value:$('vs').value;
  chooseQuarter($('q').value,target,v);
}
function pageLink(ref,full=true){
  const src=ref.source.slice(0,4)+(ref.source.endsWith('4')?' annual':' Q'+ref.source.at(-1));
  const el=node('a',full?src+' · p. '+ref.page:'p. '+ref.page);
  el.href=ref.url;el.target='_blank';el.rel='noopener noreferrer';
  el.setAttribute('aria-label',src+' PDF page '+ref.page+' · '+ref.items.join(' and '));
  return el;
}
function describe(row,scope){
  const el=node('div');
  el.append(node('strong',period(row.q,scope)+' '+row.year+' '));
  const refs=links(row,scope,bundle.sources);
  if(!refs.length)el.append(' · No quarterly figures in this archive.');
  for(const r of refs){
    el.append(node('br'),pageLink(r),' · '+r.items.join(' and '));
    if(Number(r.source.slice(0,4))!==row.year)el.append(' (comparative column)');
  }
  if(refs.length===1&&refs[0].items.length===1)el.append(' only');
  return el;
}
function metric(value,scale,type) {
  const span=node('span','','track '+type);const bar=node('i');
  bar.style.height=(value===null?0:100*value/scale)+'%';
  span.append(bar);return span;
}
function drawYears(row,base,scope) {
  const same=bundle.rows.filter(a=>a.q===row.q);
  const max=Math.max(1,...same.map(r=>asNumber(r,scope,'passengers')??0));
  const scale=Math.ceil(max/250)*250;
  const active=document.activeElement?.dataset?.year;
  set('scale','0 to '+format(scale));
  set('trend',period(row.q,scope)+' across years');
  $('bars').replaceChildren();$('table').replaceChildren();
  for(const r of same) {
    const p=asNumber(r,scope,'passengers'),o=asNumber(r,scope,'ontime');
    const op=o===null?'—':format(o)+'%';
    const b=node('button','',r===base?'year compare':'year');
    b.dataset.year=String(r.year);
    b.setAttribute('aria-pressed',String(r===row));
    b.setAttribute('aria-label',r.year+' · '+(p===null?'passengers unavailable':format(p)+' thousand passengers')+
      ' · '+(o===null?'punctuality unavailable':op+' on time')+(r===base?' · comparison year':''));
    b.append(node('span',String(r.year)),node('span',format(p)),metric(p,scale,'pax'),metric(o,100,'otp'),node('span',op));
    b.onclick=()=>selectYear(String(r.year));$('bars').append(b);
    const tr=node('tr','',r===row?'active':'');
    const sources=node('td');const refs=links(r,scope,bundle.sources);
    for(const ref of refs)sources.append(pageLink(ref,false),' ');
    if(!refs.length)sources.textContent='—';
    tr.append(node('th',String(r.year)),node('td',format(p)),node('td',op),sources);
    $('table').prepend(tr);
  }
  if(active)$('bars').querySelector('[data-year="'+active+'"]')?.focus({preventScroll:true});
}
function render(){
  const row=current(),scope=$('scope').value;
  const base=bundle.rows.find(r=>r.year===Number($('vs').value)&&r.q===row.q);
  const {p,o,p0,o0,growth,points}=compare(row,base,scope);
  set('title',period(row.q,scope)+' '+row.year+(scope==='ytd'?' · '+(row.q===4?'full year':'year to date'):' · Q'+row.q));
  set('reference','Compared with '+period(row.q,scope)+' '+base.year);
  set('passengers',format(p));
  set('ontime',o===null?'—':format(o)+'%');
  set('passengers-change',growth===null?'No matched count':signed(growth)+'% vs '+format(p0)+' thousand');
  set('ontime-change',points===null?'No matched rate':signed(points)+' percentage point'+(Math.abs(points)===1?'':'s')+' vs '+format(o0)+'%');
  let desc='A dash means this figure is unavailable. Choose another year or switch to year to date.';
  if(growth!==null&&points!==null){
    const change=(n,percent)=>n===0?'was unchanged':(n>0?'rose ':'fell ')+format(Math.abs(n))+(percent?'%':' percentage point'+(Math.abs(n)===1?'':'s'));
    desc='Passenger traffic '+change(growth,true)+' and on-time performance '+change(points,false)+'.';
  }
  set('reading',desc);
  const pos=bundle.rows.indexOf(row);
  $('back').disabled=pos===0;$('next').disabled=pos===bundle.rows.length-1;
  drawYears(row,base,scope);
  $('refs').replaceChildren(describe(row,scope),describe(base,scope));
  const url=new URL(location.href);url.search='';
  for(const key of ['year','vs','q','scope','edition'])url.searchParams.set(key,$(key).value);
  $('share').href=url;history.replaceState(null,'',url);
}
function step(d){
  const row=bundle.rows[bundle.rows.indexOf(current())+d];
  if(row)chooseQuarter(row.q,row.year,row.year-1);
}
function failure(){
  $('app').hidden=true;
  set('status','The saved reports could not be read. Reload to try again or open VIA Rail’s archive.');
  const a=node('a',' Official reports ↗');a.href='https://corpo.viarail.ca/en/annual-and-quarterly-reports';$('status').append(a);
}
async function load(first){
  const token=++revision;
  const selected=status.history.find(x=>x.sha256===$('edition').value);
  const path='./archive/'+selected.sha256+'.json';
  const prev=first?search:new URLSearchParams(location.search);
  $('app').hidden=true;set('status','Reading saved reports…');
  try {
    const loaded=await data(path);
    if(token!==revision)return;
    if(loaded.rows.length!==selected.count)throw Error('incomplete report');
    snapshot=selected;bundle=loaded;
    $('bundle').href=path;
    const newest=bundle.rows.at(-1);
    set('checked','Archive captured '+snapshot.captured.slice(0,10)+' · '+Object.keys(bundle.sources).length+' reports through Q'+newest.q+' '+newest.year+'. Directory checked '+status.checked_at.slice(0,10)+'.');
    $('scope').value=prev.get('scope')==='ytd'?'ytd':'quarter';
    chooseQuarter(prev.get('q')||newest.q,prev.get('year')||newest.year,prev.get('vs'));
    set('status','');$('app').hidden=false;
  }catch { if(token===revision)failure(); }
}
$('csv').onclick=()=>{
  const url=URL.createObjectURL(new Blob([rowsCSV(bundle,snapshot.captured)],{type:'text/csv;charset=utf-8'}));
  const a=node('a');a.href=url;a.download='via-rail-'+snapshot.captured.slice(0,10)+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
$('q').onchange=()=>chooseQuarter($('q').value,$('year').value,$('vs').value);
$('year').onchange=()=>chooseQuarter($('q').value,$('year').value,$('vs').value);
$('vs').onchange=render;$('scope').onchange=render;$('edition').onchange=()=>load(false);
$('back').onclick=()=>step(-1);$('next').onclick=()=>step(1);
try{
  status=await data('./status.json');
  options('edition',[...status.history].reverse().map(h=>[h.sha256,h.captured.slice(0,16).replace('T',' ')+' UTC · '+h.latest]),search.get('edition'));
  await load(true);
}catch { failure(); }
