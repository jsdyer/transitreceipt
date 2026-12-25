// The dashboard and city comparison use the same immutable monthly file.
export const panels=['compare','connection','routes','networks','england','finland'];
const saved=new Map();
export async function read(name){
  if(!saved.has(name))saved.set(name,fetch('./data/world/'+name+'.json').then(async r=>{
    if(!r.ok)throw Error('Unavailable');return r.json();
  }).catch(e=>{saved.delete(name);throw e;}));
  return saved.get(name);
}
