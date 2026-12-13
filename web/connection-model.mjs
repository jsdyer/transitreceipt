// All arithmetic uses one local clock in seconds. Use elapsed times on a clock-change day.
const DAY=86400;
const elapsed=(a,b)=>(b-a+DAY)%DAY;
const closeTo=(a,b)=>a+elapsed(a-DAY/2,b)-DAY/2;
export function clock(sec){
  const t=elapsed(0,sec);
  return [Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(n=>String(n).padStart(2,'0')).join(':');
}
function read(value){
  if(!/^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$/.test(value))throw Error('Enter every time as a valid local clock time.');
  const [h,m,s=0]=value.split(':').map(Number);
  return h*3600+m*60+s;
}
export function transfer({scheduled,actual,walk,planned,left,next}){
  const due=read(scheduled),arrival=closeTo(due,read(actual)),connection=due+elapsed(due,read(planned));
  const departed=closeTo(connection,read(left)),following=departed+elapsed(departed,read(next));
  if(!/^\d+$/.test(walk)||Number(walk)>720)throw Error('Enter the transfer walk in whole minutes from 0 to 720.');
  if(connection-due>=DAY/2||following-departed>=DAY/2||following===departed)
    throw Error('Check the times. Allow less than 12 hours to the planned bus and a later departure within 12 hours of the first.');
  if(Math.abs(arrival-due)>=DAY/2||Math.abs(departed-connection)>=DAY/2)
    throw Error('Adjust times within 12 hours of schedule.');
  const steps=Number(walk)*60,ready=arrival+steps,slack=connection-due-steps;
  if(slack<0)throw Error('The walk was longer than the scheduled transfer. Choose a later planned departure or a shorter walk.');
  const margin=departed-ready,missed=margin<0;
  if(ready>following)throw Error('Both buses had already left. Enter the departure you actually caught in the last box.');
  const boarded=missed?following:departed;
  const wait=boarded-ready;
  return {due,arrival,connection,departed,following,ready,steps,margin,missed,boarded,wait,slack,
    extra:wait-slack,delay:boarded-connection,gap:boarded-departed,cutoff:departed-steps};
}
export function fromReceipt({due,seen},walk=3,buffer=2,interval=15){
  return {scheduled:clock(due),actual:clock(seen),walk:String(walk),planned:clock(due+60*(walk+buffer)),
    left:clock(due+60*(walk+buffer)),next:clock(due+60*(walk+buffer+interval))};
}
export const examples=[
 ['Late arrival',{scheduled:'08:00',actual:'08:04',walk:'3',planned:'08:05',left:'08:05',next:'08:20'}],
 ['Bus waited',{scheduled:'08:00',actual:'08:04',walk:'3',planned:'08:05',left:'08:08',next:'08:20'}],
 ['Across midnight',{scheduled:'23:53',actual:'23:59',walk:'2',planned:'23:58',left:'23:58',next:'00:28'}]
];
