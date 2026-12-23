import {change,monthLabel,percent} from './compare-model.mjs';
import {baseline,series,times} from './departure-model.mjs';
import {comparisonCSV,comparisonGap,comparisonOptions,comparisonRows} from './ticket-model.mjs';

const $=id=>document.getElementById(id);
const node=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
function setOption(select,value){
  if([...select.options].some(o=>o.value===value))select.value=value;
}

export function mountTicket({months,city,shared,share}){
  const win=city==='winnipeg',versus=$('versus'),days=$('commute-days'),slot=$('commute-time');
  const results=$('side-results'),copyStatus=$('copy-status'),manual=$('manual-link');
  let selected,route,rows,preferred=shared.get('against');
  if(win){
    slot.replaceChildren(new Option('All day','all'),...times.map((label,i)=>new Option(label,i)));
    setOption(days,shared.get('days'));
    setOption(slot,shared.get('slot'));
  }else{
    $('matchup-title').textContent='Compare months';
    $('commute-filters').hidden=true;
  }

  function update(){
    copyStatus.textContent='';
    manual.hidden=true;
    rows=comparisonRows(months,selected,city,route,versus.value,days.value,slot.value);
    results.replaceChildren();
    for(const {label,rate,split} of rows){
      const row=node('div',''),meter=node('span',''),fill=node('i','');
      row.className='pair-row';
      row.append(node('b',label));
      if(split)row.append(node('small',split.total.toLocaleString('en-CA')+' departures'));
      row.append(node('strong',percent(rate)));
      fill.style.width=(rate??0)+'%';
      meter.append(fill);
      row.append(meter);
      results.append(row);
    }
    const gap=comparisonGap(rows);
    const subject=rows[0].label==='All routes'?'The overall on-time rate':
      'The on-time rate '+(win?'for ':'in ')+rows[0].label;
    const note=gap==null?'No comparison for this selection. Try another time or month.':
      gap===0?'On-time rates are even to one decimal place.':
      subject+' was '+Math.abs(gap).toFixed(1)+' percentage point'+(Math.abs(gap)===1?'':'s')+
      (gap>0?' higher.':' lower.');
    results.append(node('p',note));
    $('save-result').disabled=gap==null;
  }
  function show(row,code,rate){
    selected=row;
    route=code;
    const {options,value}=comparisonOptions(months,row,city,route,preferred);
    if(preferred!=null)preferred=value;
    versus.replaceChildren(...options.map(([id,label])=>new Option(label,id)));
    setOption(versus,value);
    const other=baseline(series(months,row,city,code),row.month);
    const delta=change(rate,other?.rate);
    $('period-delta').textContent=delta==null?'':(delta>0?'+':'')+delta.toFixed(1)+' pts vs '+monthLabel(other.month);
    update();
  }
  function addParams(params){
    if(versus.options.length)params.set('against',versus.value);
    if(win&&days.value!=='both')params.set('days',days.value);
    if(win&&slot.value!=='all')params.set('slot',slot.value);
  }
  for(const select of [versus,days,slot])select.onchange=()=>{
    if(select===versus)preferred=versus.value;
    update();
    share();
  };
  $('copy-result').onclick=async()=>{
    share();
    try{
      await navigator.clipboard.writeText(location.href);
      copyStatus.textContent='Comparison link copied.';
    }catch{
      copyStatus.textContent='Select and copy this link.';
      manual.hidden=false;
      manual.value=location.href;
      manual.select();
    }
  };
  $('save-result').onclick=()=>{
    const link=document.createElement('a');
    link.download='transit-receipt-'+city+'-'+selected.month+'.csv';
    link.href=URL.createObjectURL(new Blob([comparisonCSV(rows)],{type:'text/csv;charset=utf-8'}));
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  };
  return {show,addParams};
}

export function stopExamples(city){
  const examples={translink:['99','Metrotown','#50913'],halifax:['1','Mumford','#6107'],laval:['151','Montmorency','#40151']};
  const field=$('bus-search');
  for(const term of examples[city]){
    const button=node('button',term);
    button.onclick=()=>{
      field.value=term;
      field.focus();
      field.dispatchEvent(new Event('input',{bubbles:true}));
    };
    $('bus-examples').append(button);
  }
  const link=$('service-link'),copy=$('copy-service'),status=$('service-status');
  new MutationObserver(()=>{
    copy.hidden=link.hidden;
    status.textContent='';
  }).observe(link,{attributes:true,attributeFilter:['href','hidden']});
  copy.onclick=async()=>{
    try{
      await navigator.clipboard.writeText(link.href);
      status.textContent='Timetable link copied.';
    }catch{
      status.textContent='Use “Link to this timetable” to open and copy the address.';
    }
  };
}

export function toolFinder(){
  const filter=$('tool-filter'),links=[...$('world-tabs').querySelectorAll('a')];
  function find(){
    const query=filter.value.trim().toLowerCase();
    for(const a of links)a.hidden=!a.textContent.toLowerCase().includes(query);
    const count=links.filter(a=>!a.hidden).length;
    $('tool-total').textContent=count?count+' tool'+(count===1?'':'s'):'No matches. Try a city or clear the search.';
  }
  filter.oninput=find;
  $('more-tools').addEventListener('toggle',()=>{
    // Opening can dispatch its toggle after the first input event.
    if (!$('more-tools').open) filter.value='';
    find();
    $('world-tabs').scrollTop=0;
  });
}
