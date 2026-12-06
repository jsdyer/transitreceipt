// CAD cents. TransLink Bylaw 159-2025, s.3 and Schedule A.
const homes={apt:177400,town:283700,duplex:283700,house:341600,lane:0};
const floors={retail:144,office:116,institution:56,industry:34};
export const presets={
 shops:['apt',100,60,'retail',10000],
 small:['apt',100,29,'retail',0],
 larger:['apt',100,30,'retail',0],
 industry:['apt',0,60,'industry',150000]
};
export function quote(type,count,size,use,area){
 if(!Object.hasOwn(homes,type)||!Object.hasOwn(floors,use)||
    !Number.isInteger(count)||count<0||count>10000||
    !Number.isInteger(area)||area<0||area>10000000||
    (type==='apt'&&count>0&&(!Number.isFinite(size)||size<1||size>2000||Math.abs(size*100-Math.round(size*100))>1e-8)))return null;
 const small=type==='apt'&&count>0&&size<=29;
 const unit=small?0:homes[type],rate=floors[use];
 const housing=unit*count,other=rate*area;
 return {unit,rate,housing,other,total:housing+other,small};
}
