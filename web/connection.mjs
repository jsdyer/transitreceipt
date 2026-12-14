import {transfer,clock,fromReceipt,examples} from './connection-model.mjs';
const $=id=>document.getElementById('cx-'+id);
const create=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
const when=n=>clock(n).replace(/:00$/,'')+(n>=86400?' (+1 day)':n<0?' (day before)':'');
const length=n=>[Math.floor(n/60)?Math.floor(n/60)+' min':'',n%60?n%60+' sec':''].filter(Boolean).join(' ')||'0 min';
const ids=Object.keys(examples[0][1]);
let selected=null,source='Example',model=null;
const result=$('result');
function lane(title,times,max){
  const [start,walk,end]=times;
  const p=create('p',title+' · '+when(start)+' → '+when(end));
  const bar=create('div','');bar.className='cx-bar';bar.setAttribute('aria-hidden','true');
  for(const duration of [walk,end-start-walk]){
    const piece=create('span','');
    piece.style.width=100*duration/max+'%';bar.append(piece);
  }
  result.append(p,bar,create('small',length(walk)+' walk + '+length(end-start-walk)+' waiting'));
}
function calculate(){
  $('source').textContent=source;
  result.replaceChildren();
  model=null;
  try{model=transfer(Object.fromEntries(ids.map(id=>[id,$(id).value])));}
  catch(error){result.append(create('h3','Check the transfer'),create('p',error.message));}
  for(const id of ['earlier','later','cutoff']) $(id).disabled=!model;
  if(!model)return;
  const {due,arrival,steps,connection,departed,boarded,delay,gap,margin,extra,missed,ready,wait,slack,cutoff}=model;
  result.append(create('h3',missed?'Missed by '+length(-margin):margin?'Made it with '+length(margin)+' to spare':'Made it exactly at departure'));
  const big=create('strong',extra?length(Math.abs(extra))+(extra>0?' extra waiting':' less waiting'):'No extra waiting');
  big.className='cx-time';
  result.append(big,create('p',delay?'You left '+length(Math.abs(delay))+(delay>0?' later':' earlier')+' than planned.':'You left on schedule.'));
  const max=Math.max(1,steps+wait,steps+slack);
  lane('Plan',[due,steps,connection],max);
  lane('Journey',[arrival,steps,boarded],max);
  result.append(create('p','Ready at '+when(ready)+'. '+(missed?'The bus left at '+when(departed)+'. The gap between departures was '+length(gap)+'. ':'')+'Arrive by '+when(cutoff)+' to catch the first bus.'));
}
function populate(values,note,credit=''){
  source=note;
  $('credit').textContent=credit;$('credit').hidden=!credit;
  for(const id of ids)$(id).value=values[id];
  calculate();
}
export function testTimetable(values,note,credit=''){
  populate(values,note,credit);
  document.querySelector('[data-view="connection"]').click();
}
function custom(){
  if(!source.startsWith('Edited'))source='Edited times · '+source;
  calculate();
}
for(const [title,values] of examples){
  const btn=create('button',title);
  btn.onclick=()=>populate(values,'Example · '+title+' · Replace any time with your own.');
  $('examples').append(btn);
}
for(const id of ids)$(id).oninput=custom;
for(const [id,change] of [['earlier',-60],['later',60],['cutoff',0]]){
  $(id).onclick=()=>{$('actual').value=clock(change?model.arrival+change:model.cutoff);custom();};
}
const load=create('button','Use selected stop receipt');
load.hidden=load.disabled=true;
$('examples').append(load);
export function offerReceipt(receipt){
  selected=receipt;load.hidden=load.disabled=!receipt;
  $('open').disabled=!receipt;
  load.title=receipt?receipt.title:'Choose a stop receipt with a timetable and a later sighting.';
  $('open').title=load.title;
}
function useReceipt(){
  if(!selected)return;
  populate(fromReceipt(selected),selected.title+' · Arrival uses a vehicle sighting. The 3 min walk and departures 5 and 20 min after the scheduled arrival are examples. Replace them with your own times.',selected.credit);
}
load.onclick=useReceipt;
$('open').onclick=()=>{
  useReceipt();
  const tab=document.querySelector('[data-view="connection"]');
  tab.click();
};
populate(examples[0][1],'Example · Late arrival · Replace any time with your own.');
