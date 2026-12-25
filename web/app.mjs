import {start,stopCity,savedAnswer} from './rider.mjs?v=small1';
import './connection.mjs';

start();
const $=id=>document.getElementById(id);
const original=new URLSearchParams(location.search);
const methodLink=document.querySelector('footer a[href="#method"]');
if(original.get('agency')==='laval'){
  methodLink.href='#sample-brief';
  methodLink.onclick=()=>{
    const details=$('sample-brief').querySelector('details');
    if(details)details.open=true;
  };
} else if (stopCity) {
  // The receipt explorer, chart and alert code only apply to saved stops.
  import('./archive.mjs').catch(()=>{
    $('load').textContent='Could not open the saved stop tools. Reload to retry.';
    savedAnswer('The archive is unavailable.','Check the agency’s schedule for current information.');
  });
} else {
  methodLink.href='#about-results';
  methodLink.onclick=()=>{$('about-results').open=true;};
}
