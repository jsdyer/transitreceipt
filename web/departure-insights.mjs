import {monthLabel,percent} from './compare-model.mjs';
import {baseline,byRoute,byTime,metrics,monthWindow,series,times} from './departure-model.mjs';

const el=(tag,text='',css='')=>Object.assign(document.createElement(tag),{textContent:text,className:css});
const n=value=>value.toLocaleString('en-CA');
const label={early:'Early',inside:'On time',late:'Late'};
const meaning={early:'more than 1 minute early',inside:'on time',late:'more than 5 minutes late'};
const fullMonth=value=>new Date(value+'-01T12:00:00Z').toLocaleDateString('en-CA',{month:'long',timeZone:'UTC'});

function button(text,css,click) {
  const b=el('button',text,css);
  b.type='button';
  b.onclick=click;
  return b;
}

function picker(id,description,options,value) {
  const select=el('select');
  select.id=id;
  select.setAttribute('aria-label',description);
  options.forEach(([key,title])=>select.add(new Option(title,key)));
  if(value!=null)select.value=value;
  return select;
}

function panel(id,title) {
  const section=el('section');
  section.id=id;
  const head=el('div','','di-head');
  head.append(el('h3',title));
  section.append(head);
  return section;
}

function bar(text,rate,metric,click) {
  const b=button('','di-bar',click);
  const track=el('span','','di-track');
  track.setAttribute('aria-hidden','true');
  const ink=el('span');
  ink.style.width=rate+'%';
  track.append(ink);
  b.dataset.colour=metric;
  b.append(el('span',text),track,el('strong',percent(rate)));
  return b;
}

function timePanel({selected,route},previous) {
  const box=panel('di-times','Time of day');
  const days=picker('di-days','Days for time of day chart',
    [['both','All days'],['0','Mon–Fri'],['1','Sat–Sun']],previous.querySelector('#di-days')?.value);
  box.firstChild.append(days);
  const tabs=el('div','','di-tabs'),rows=el('div'),note=el('p','','di-detail');
  note.setAttribute('role','status');
  let metric=previous.querySelector('[data-metric][aria-pressed=true]')?.dataset.metric||'late';
  for(const key of metrics) {
    const choice=button(label[key],'',()=>{metric=key;update();});
    choice.dataset.metric=key;
    tabs.append(choice);
  }
  function update() {
    for(const tab of tabs.children)tab.setAttribute('aria-pressed',String(tab.dataset.metric===metric));
    const {rows:counts,peak}=byTime(selected,route,days.value,metric);
    function highlight(slot) {
      for(const b of rows.children)b.setAttribute('aria-pressed',String(Number(b.dataset.slot)===slot));
      if(slot<0){
        note.textContent='No recorded departures on these days. Try All days.';
        return;
      }
      const row=counts[slot];
      const total=n(row.total),hits=n(row.counts[metrics.indexOf(metric)]);
      note.replaceChildren(el('strong',times[slot]+' · '),hits+' of '+total+' departures were '+meaning[metric]+'.');
    }
    rows.replaceChildren();
    counts.forEach((row,i)=>{
      if(!row.total)return;
      const b=bar(times[i],row[metric],metric,()=>highlight(i));
      b.dataset.slot=i;
      b.setAttribute('aria-label',times[i]+', '+percent(row[metric])+' '+label[metric].toLowerCase()+', show counts');
      rows.append(b);
    });
    highlight(peak);
  }
  days.onchange=update;
  box.append(tabs,rows,note);
  update();
  return box;
}

function historyPanel(context,all,annual=false,limit=6) {
  const {selected,chooseMonth,route}=context;
  const current=selected.month;
  const box=panel(annual?'di-years':'di-history',annual?fullMonth(current)+' by year':'On time by month');
  const range=annual?all:monthWindow(all,current,limit);
  let partial=false;
  for(const r of range){
    const text=monthLabel(r.month)+(r.partial?' *':'');
    const b=bar(text,r.rate,'inside',()=>chooseMonth(r.month));
    b.dataset.month=r.month;
    b.setAttribute('aria-pressed',String(r.month===current));
    const count=r.total?' of '+n(r.total)+' departures':'';
    b.title=monthLabel(r.month)+' · '+percent(r.rate)+count+' on time'+(r.partial?' · incomplete month':'');
    b.setAttribute('aria-label',b.title);
    partial ||= r.partial;
    box.append(b);
  }
  const note=el('p','','di-detail');
  if(annual) {
    note.textContent='Choose a year to see the same month in Edmonton.';
  } else {
    const prior=baseline(all,current);
    if(prior) {
      const jump=button(monthLabel(prior.month),'di-link',()=>chooseMonth(prior.month));
      jump.dataset.month=prior.month;
      note.append('In ',jump,prior.partial?' *':'',', ',el('strong',percent(prior.rate)),' of departures were on time.');
      partial ||= prior.partial;
    } else note.textContent='Choose a month to see its results.';
    if(route)note.append(' Only months with the same route number and name appear.');
  }
  if(partial)note.append(el('small','* City records cover part of the month.'));
  box.append(note);
  return box;
}

function routePanel({selected,route,chooseRoute},previous) {
  const box=panel('di-routes','Compare routes');
  const sort=picker('di-sort','Order routes by',
    [['total','Most departures'],['late','Highest late share'],['early','Highest early share'],['inside','Highest on-time share']],
    previous.querySelector('#di-sort')?.value);
  box.firstChild.append(sort);
  const intro=el('p','','di-intro'),list=el('div'),pager=el('div','','di-pager');
  intro.append(monthLabel(selected.month)+' · Choose a route to see its results above.');
  if(route)intro.append(' ',button('Show all routes','di-link',()=>chooseRoute('')));
  const back=button('← Previous','',()=>{index-=size;show();});
  const next=button('Next →','',()=>{index+=size;show();});
  const count=el('span');
  count.setAttribute('role','status');
  pager.append(back,count,next);
  const size=5;
  let index=0,rows=[];
  function show() {
    const metric=sort.value==='total'?'inside':sort.value;
    const head=el('div','','di-route di-labels');
    head.append(el('span','Route'),el('span','Departures'),el('span',label[metric]));
    list.replaceChildren(head);
    rows.slice(index,index+size).forEach(row=>{
      const b=button('','di-route',()=>chooseRoute(row.code));
      b.dataset.route=row.code;
      b.dataset.colour=metric;
      b.setAttribute('aria-pressed',String(route===row.code));
      const name=el('span','','di-name');
      name.append(el('b',row.code),el('span',row.name));
      b.append(name,el('span',n(row.total)),el('strong',percent(row[metric])));
      b.setAttribute('aria-label','Route '+row.code+' '+row.name+', '+n(row.total)+' departures, '+percent(row[metric])+' '+label[metric].toLowerCase());
      list.append(b);
    });
    count.textContent=(index+1)+'–'+Math.min(index+size,rows.length)+' of '+rows.length;
    back.disabled=index===0;
    next.disabled=index+size>=rows.length;
    pager.hidden=rows.length<=size;
  }
  function reset(followRoute) {
    rows=byRoute(selected,sort.value);
    const position=followRoute?rows.findIndex(r=>r.code===route):-1;
    index=position>0?Math.floor(position/size)*size:0;
    show();
  }
  sort.onchange=()=>reset(false);
  reset(true);
  box.append(intro,list,pager);
  return box;
}

export function renderInsights(context) {
  const {months,selected,city,route}=context;
  const area=document.getElementById('departure-insights');
  const focus=document.activeElement;
  const active=area.contains(focus)?focus:null;
  const items=series(months,selected,city,route);
  const panels=[];
  if(items.length) {
    if(city==='winnipeg')panels.push(timePanel(context,area));
    const years=city==='edmonton'?series(months,selected,city,route,true):[];
    panels.push(historyPanel(context,items,false,Math.max(6,years.length)));
    if(years.length>1)panels.push(historyPanel(context,years,true));
  }
  if(city==='winnipeg')panels.push(routePanel(context,area));
  area.replaceChildren(...panels);
  if(active?.dataset.month){
    const scope=active.closest('#di-years')?'#di-years':'#di-history';
    const match=area.querySelector(scope+' [data-month][aria-pressed=true]');
    match?.focus({preventScroll:true});
  } else if(active){
    const heading=document.getElementById('headline');
    heading.tabIndex=-1;
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:'center',behavior:'instant'});
  }
}
