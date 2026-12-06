import {presets,quote} from './model.mjs';
const el=id=>document.getElementById(id);
const fields=['housing','homes','size','use','area'].map(el);
const [housing,homes,size,use,area]=fields,answer=el('answer'),share=el('share');
const money=c=>(c/100).toLocaleString('en-CA',{style:'currency',currency:'CAD',minimumFractionDigits:c%100?2:0});
const num=n=>n.toLocaleString('en-CA');
function add(parent,tag,text,cls){
 const node=document.createElement(tag);
 node.textContent=text;
 if(cls)node.className=cls;
 parent.append(node);return node;
}
function render(){
 const count=homes.valueAsNumber,feet=area.valueAsNumber;
 const hide=housing.value!=='apt'||count===0;
 el('size-label').hidden=hide;
 const q=quote(housing.value,count,size.valueAsNumber,use.value,feet);
 for(const b of document.querySelectorAll('[data-pick]'))b.setAttribute('aria-pressed',String(fields.every((f,i)=>f.value===String(presets[b.dataset.pick][i]))));
 answer.replaceChildren();share.hidden=!q;
 el("jump").textContent=q?money(q.total)+" · See breakdown ↓":"Check project inputs ↓";
 if(!q){answer.textContent='Use whole counts from 0 to 10,000 homes and 0 to 10 million ft². Apartment sizes can be 1 to 2,000 m² with up to two decimals.';return}
 add(answer,'small','TRANSLINK   /   2026   /   CAD');
 add(answer,'h3','Development charge');
 add(answer,'strong',money(q.total));
 const rail=add(answer,'div','','rail');rail.setAttribute('aria-hidden','true');
 if(q.total){
  add(rail,'i','','home').style.width=100*q.housing/q.total+'%';
  add(rail,'i','','other').style.width=100*q.other/q.total+'%';
 }
 add(answer,'h4','Homes · '+money(q.housing),'home');
 add(answer,'p',num(count)+' × '+money(q.unit)+' per unit');
 add(answer,'h4',use.selectedOptions[0].text+' · '+money(q.other),'other');
 add(answer,'p',num(feet)+' ft² × '+money(q.rate));
 let note='The two uses are assessed separately. Change the use while keeping the floor area fixed.';
 if(q.small)note='The model assumes every apartment qualifies for the small-unit exemption. Set the area of each home to 30 m² to see the ordinary charge.';
 else if(!hide)note='Each apartment exceeds 29 m². Try 29 m² to see the exemption for qualifying self-contained homes.';
 else if(housing.value==='lane'&&count)note='Qualifying coach and laneway houses are exempt under section 3(3).';
 add(answer,'p',note,'note');
 const url=new URL(location.href);
 url.search=new URLSearchParams(fields.filter(f=>!hide||f!==size).map(f=>[f.id,f.value]));
 url.hash='lab';share.href=url;
}
const query=new URLSearchParams(location.search);
for(const f of fields){
 if(query.has(f.id))f.value=query.get(f.id);
 f.oninput=render;
}
for(const b of document.querySelectorAll('[data-pick]'))b.onclick=()=>{
 fields.forEach((f,i)=>f.value=presets[b.dataset.pick][i]);render();
};
el('old').hidden=new Date().getFullYear()<=2026;
render();el('lab').hidden=false;
