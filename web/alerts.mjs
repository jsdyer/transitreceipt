// GTFS selectors are alternatives. Within a selector every stated field is required.
export function applies(alert,entity,point,at){
  const [trip_id,start_date,start_time,stop_id]=point.target.split('|');
  if(entity.split(':')[1]!==stop_id)return false;
  const fields={stop_id,route_id:point.route,agency_id:point.agency_id,route_type:point.route_type,
    direction_id:point.direction_id,'trip.direction_id':point.direction_id,'trip.route_id':point.route,
    'trip.trip_id':trip_id,'trip.start_date':start_date,'trip.start_time':start_time};
  return (!alert.periods.length || alert.periods.some(([start,end])=>
    (start==null || at>=start) && (end==null || at<end))) &&
    alert.selectors.some(s=>Object.keys(s).length>0 &&
      Object.entries(s).every(([key,value])=>value!=='' && fields[key]===value));
}
