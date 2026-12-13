import {bands,monthLabel,yearBefore,percent,monthRows,splitMonth,change,direction} from './compare-model.mjs';

export function showComparison(ui,data,params){
  const {$,el,btn,opts,val,url,fmt}=ui;
  const rows=monthRows(data);
  const paired=rows.filter(r=>r.win?.total&&Number.isFinite(r.edmonton));
  if(!paired.length)throw Error('No shared periods');
  const get=id=>val('cp-'+id);
  const set=(id,value)=>{
    const control=$('cp-'+id);
    if([...control.options].some(o=>o.value===value))control.value=value;
  };
  let slot=Number(params.get('slot')??-1);
  if(!Number.isInteger(slot)||slot<0||slot>=bands.length)slot=-1;
  const pairs=paired.map(r=>[r.month,monthLabel(r.month)]);
  opts('cp-month',pairs);set('month',params.get('month'));
  for(const id of ['days','highlight','span'])set(id,params.get(id));
  function selected(){return paired.find(r=>r.month===get('month'));}
  function keepLink(){
    const settings={view:'compare',month:get('month'),base:get('base'),route:get('route'),days:get('days'),highlight:get('highlight'),span:get('span'),slot:slot>=0?slot:null};
    const path=url(settings);
    $('cp-share').href=path;
    if(new URLSearchParams(location.search).get('view')==='compare')history.replaceState(null,'',path);
  }
  function fill(container,value,color=''){
    const rail=el('span',null,'cp-rail'),bar=el('span',null,color);
    bar.style.width=(value??0)+'%';rail.append(bar);
    container.append(rail);
  }
  function noteDelta(n){
    if(n==null)return 'No second month';
    if(!n)return 'Unchanged to 0.1 percentage points';
    return Math.abs(n).toFixed(1)+' percentage '+(Math.abs(n)===1?'point':'points')+(n>0?' higher':' lower');
  }
  function card(city,share,delta,details,cls=''){
    const box=el('article',null,'sheet '+cls);
    box.append(el('h3',city),el('strong',percent(share),'cp-rate'));
    fill(box,share,cls);
    box.append(el('b',noteDelta(delta),'cp-shift'),el('p',details,'note'));
    return box;
  }
  function trend(){
    const scope=get('span'),period=get('month');
    const show=scope==='edmonton'?rows:scope==='all'?paired:paired.slice(0,12);
    if(!show.some(r=>r.month===period))show.push(selected());
    const head=el('div',null,'cp-line cp-th');
    head.append(el('span','Month'),el('span','Winnipeg'),el('span','Edmonton'));
    const table=$('cp-trend');table.replaceChildren(head);
    for(const row of show){
      const hasBoth=row.win?.total&&Number.isFinite(row.edmonton);
      const line=hasBoth?btn('',()=>{
        set('month',row.month);slot=-1;refresh();$('cp-month').focus();
      },'cp-line'):el('div',null,'cp-line');
      if(hasBoth)line.setAttribute('aria-pressed',String(row.month===period));
      line.append(el('span',monthLabel(row.month)));
      const rates=[row.win?.inside,row.edmonton];
      for(const [i,n] of rates.entries()){
        const cell=el('span',null,'cp-series');
        cell.append(el('b',percent(n)));fill(cell,n,i?'second':'');
        line.append(cell);
      }
      line.setAttribute('aria-label',monthLabel(row.month)+' · Winnipeg '+percent(rates[0])+' · Edmonton '+percent(rates[1]));
      table.append(line);
    }
  }
  function cards(){
    const row=selected(),base=paired.find(r=>r.month===get('base'));
    const w=change(row.win.inside,base?.win.inside),e=change(row.edmonton,base?.edmonton);
    $('cp-cards').replaceChildren(
      card('Winnipeg',row.win.inside,w,fmt(row.win.counts[1])+' of '+fmt(row.win.total)+' recorded stop departures inside the window.'),
      card('Edmonton',row.edmonton,e,'Published share of bus trips at timing points. Trip count unavailable.','second')
    );
    const caption=base?monthLabel(row.month)+' compared with '+monthLabel(base.month)+'. ':monthLabel(row.month)+'. ';
    $('cp-insight').textContent=caption+direction(w,e);
    $('cp-status').textContent=caption+fmt(paired.length)+' shared '+(paired.length===1?'month':'months')+' · Checked '+data.checked.slice(0,10)+'.';
    keepLink();
  }
  function detail(){
    const r=selected(),w=r.winnipeg,route=get('route'),metric=get('highlight');
    const key={late:'over five minutes late',early:'over one minute early',inside:'inside the window'}[metric];
    const {times,all}=splitMonth(w,route,get('days'));
    $('cp-selected').textContent=monthLabel(r.month)+' · '+Object.keys(w.routes).length+' routes · '+w.days.filter(day=>day.some(Boolean)).length+' days with records · '+fmt(w.omitted)+' rows excluded.';
    const base=paired.find(item=>item.month===get('base'));
    const same=base&&(!route||base.winnipeg.routes[route]?.[0]===w.routes[route][0]);
    const other=same?splitMonth(base.winnipeg,route,get('days')):null;
    function prior(current,reference){
      if(!base||!current.total)return '';
      const period=monthLabel(base.month);
      if(!same)return 'No matching route number and name in '+period+'.';
      if(!reference.total)return 'No matching records in '+period+'.';
      return period+' · '+percent(reference[metric])+' '+key+' across '+fmt(reference.total)+' departures. '+monthLabel(r.month)+' · '+noteDelta(change(current[metric],reference[metric])).toLowerCase()+'.';
    }
    $('cp-prior').textContent=prior(all,other?.all);
    const high=times.map(t=>t[metric]??-1);
    if(slot<0)slot=high.indexOf(Math.max(...high));
    $('cp-summary').textContent=all.total?percent(all[metric])+' '+key+' across '+fmt(all.total)+' recorded departures.':'No recorded departures match these filters. Try another route or day group.';
    function mix(){
      const t=times[slot];
      $('cp-mix').textContent=bands[slot]+' · '+(t.total?fmt(t.counts[0])+' early, '+fmt(t.counts[1])+' inside the window and '+fmt(t.counts[2])+' late.':'No recorded departures in this band.');
      const baseline=prior(t,other?.times[slot]);
      if(baseline)$('cp-mix').append(el('span',baseline,'note'));
      [...$('cp-times').querySelectorAll('button')].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===slot)));
      keepLink();
    }
    const target=$('cp-times');target.replaceChildren();
    times.forEach((t,i)=>{
      const line=btn('',()=>{slot=i;mix();},'cp-hour');
      line.append(el('span',bands[i]),el('b',percent(t[metric])),el('small',t.total?fmt(t.total)+' departures':'No records'));
      fill(line,t[metric],metric==='inside'?'':'warm');
      target.append(line);
    });
    mix();
  }
  function refresh(base=null,route=get('route')){
    const row=selected();
    const alternatives=pairs.filter(p=>p[0]!==row.month);
    opts('cp-base',alternatives.length?alternatives:[['','No other shared month']]);
    $('cp-base').disabled=!alternatives.length;
    const earlier=alternatives.find(([m])=>m<row.month);
    if(alternatives.length)set('base',(earlier??alternatives.at(-1))[0]);
    set('base',base);
    $('cp-year').disabled=!paired.some(r=>r.month===yearBefore(row.month));
    const routes=Object.entries(row.winnipeg.routes).sort((a,b)=>a[0].localeCompare(b[0],'en',{numeric:true}));
    opts('cp-route',[['','All routes'],...routes.map(([code,[name]])=>[code,code+(name?' · '+name:'')])]);
    set('route',route);
    $('cp-span').options[0].textContent=paired.indexOf(row)>=12?'Last 12 plus selected month':'Last 12 shared months';
    cards();trend();detail();
  }
  $('cp-month').onchange=()=>{slot=-1;refresh();};
  $('cp-base').onchange=()=>{cards();detail();};
  $('cp-span').onchange=()=>{trend();keepLink();};
  $('cp-year').onclick=()=>{set('base',yearBefore(get('month')));cards();detail();};
  $('cp-latest').onclick=()=>{set('month',paired[0].month);slot=-1;refresh();};
  $('cp-reset').onclick=()=>{
    for(const id of ['days','highlight','span','month'])$('cp-'+id).selectedIndex=0;
    slot=-1;refresh(null,'');
  };
  for(const id of ['cp-route','cp-days','cp-highlight'])$(id).onchange=()=>{slot=-1;detail();};
  $('cp-board').hidden=false;
  refresh(params.get('base'),params.get('route'));
}
