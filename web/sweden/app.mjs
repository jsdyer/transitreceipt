import {validate,warning,select,ranges,bin,clock,delta} from './model.mjs';

const el=id=>document.getElementById(id);
function node(tag,label,cls=''){
  const n=document.createElement(tag);
  if(label!==undefined)n.textContent=label;
  if(cls)n.className=cls;
  return n;
}
const tick=s=>s.slice(0,19).replace('T',' ')+' UTC';
const number=n=>n.toLocaleString('en-CA');
function departure(label,value,day){
  const item=node('div',undefined,'time');
  const slot=clock(value);
  item.append(node('span',label),node('b',slot.time));
  if(slot.day!==day)item.append(node('small',slot.day));
  return item;
}
function trip(row,day){
  const li=node('li');
  const identity=node('div',undefined,'identity');
  const place=node('div');
  place.append(node('strong',row.stop),node('small','Toward '+row.towards));
  identity.append(node('b',row.route,'badge'),place);
  const change=node('strong',delta(row.delay),'change');
  change.dataset.bin=bin(row.delay);
  li.append(identity,departure('Timetable',row.scheduled,day),departure('Forecast',row.forecast,day),change);
  return li;
}
function show(data){
  const sample=data.sample;
  el('status').textContent=warning(data);
  el('status').hidden=!el('status').textContent;
  el('status').classList.toggle('alert',!el('status').hidden);
  el('checked').textContent='Last check · '+tick(data.checkedAt);
  el('checked').hidden=false;
  el('download').hidden=false;
  if(!sample)return;
  const issued=Date.parse(sample.issuedAt)/1000;
  const start=clock(issued),end=clock(issued+3600);
  el('window').append(node('strong',start.day),node('span',start.time+' – '+
    (end.day!==start.day?end.day+' ':'')+end.time+' · Stockholm time'));
  el('window').hidden=false;
  el('coverage').textContent='The feed contained '+number(sample.updates)+' trip updates, including '+
    number(sample.cancelled)+' marked as cancelled. We matched '+number(sample.matched)+
    (sample.matched===1?' trip':' trips')+' with a departure forecast in this hour.';
  el('coverage').hidden=false;
  el('checked').textContent+=' · Sample saved '+tick(sample.checkedAt);
  const route=el('route'), search=el('search'), sort=el('sort');
  for(const name of [...new Set(sample.rows.map(r=>r.route))].sort((a,b)=>a.localeCompare(b,'sv',{numeric:true}))){
    route.add(new Option(name,name));
  }
  let selected=null,ordered=[],shown=0;
  const bars=ranges.map((label,i)=>{
    const button=node('button'),bar=node('span',undefined,'bar');
    const qty=node('strong','0');
    button.type='button';
    button.dataset.bin=i;
    bar.setAttribute('aria-hidden','true');
    button.append(qty,bar,node('span',label));
    button.onclick=()=>{selected=selected===i?null:i;render();};
    el('histogram').append(button);
    return {button,qty,bar};
  });
  function more(){
    const batch=ordered.slice(shown,shown+20);
    el('trips').append(...batch.map(row=>trip(row,start.day)));
    shown+=batch.length;
    el('more').hidden=shown>=ordered.length;
    const matching=ordered.length;
    el('shown').textContent=matching
      ?number(shown)+' of '+number(matching)+(matching===1?' matched trip':' matched trips')+
       (selected!==null?' · '+ranges[selected]:'')
      :'No matches. Try another route, stop or time range.';
  }
  function render(){
    const view=select(sample.rows,{route:route.value,search:search.value,sort:sort.value,bucket:selected});
    ordered=view.ordered;
    shown=0;
    el('trips').replaceChildren();
    const max=Math.max(1,...view.totals);
    bars.forEach(({button,qty,bar},i)=>{
      const total=view.totals[i];
      button.setAttribute('aria-pressed',String(i===selected));
      button.setAttribute('aria-label',ranges[i]+' · '+number(total)+(total===1?' trip':' trips'));
      qty.textContent=number(total);
      bar.style.setProperty('--level',total/max*100+'%');
    });
    more();
  }
  function filter(){selected=null;render();}
  route.onchange=search.oninput=filter;
  sort.onchange=render;
  el('more').onclick=more;
  el('reset').onclick=()=>{route.value=search.value='';sort.value='time';filter();};
  render();
  el('report').hidden=false;
}

try{
  const res=await fetch('../data/world/sweden.json',{credentials:'omit',cache:'no-store',redirect:'error'});
  if(!res.ok)throw Error();
  show(validate(await res.json()));
}catch{
  el('status').hidden=false;
  el('status').classList.add('alert');
  el('status').textContent='The saved comparison is unavailable. Try again after the next daily check.';
}
