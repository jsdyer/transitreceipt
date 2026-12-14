// Count forecast comparisons. Separate windows can include the same journey.
export function networkSummary(network, route) {
  const key = String(route).replace(/^0+(?=\d)/, '');
  const days = Object.keys(network?.days || {}).filter(day => network.days[day]?.[key]).sort();
  if (!days.length) return null;
  let windows = 0, earlier = 0, steady = 0, later = 0;
  for (const day of days) {
    const counts = network.days[day][key];
    if (!Array.isArray(counts) || counts.length !== 4 ||
        counts.some(n => !Number.isSafeInteger(n) || n < 0)) return null;
    windows += counts[0];
    earlier += counts[1];
    steady += counts[2];
    later += counts[3];
  }
  const total = earlier + steady + later;
  if (!windows || total < windows) return null;
  return {windows, earlier, steady, later, total, from:days[0], to:days.at(-1)};
}

function element(tag, text, cls='') {
  return Object.assign(document.createElement(tag), {textContent:text, className:cls});
}

export function showNetworkMoves(panel, network, route) {
  const summary = networkSummary(network, route);
  if (!summary) return;
  const {windows, earlier, steady, later, total, from, to} = summary;
  const number = n => n.toLocaleString('en-CA');
  const day = d => new Date(d+'T12:00:00Z').toLocaleDateString('en-CA', {
    timeZone:'UTC', month:'short', day:'numeric', year:'numeric'
  });
  const range = from === to ? day(from) : day(from)+' – '+day(to);
  const result = element('p', '');
  result.append(element('strong', number(earlier+later)+' of '+number(total)),
    ' arrival estimate'+(total===1?'':'s')+' shifted by at least two minutes between checks.');
  const split = element('ul', '', 'change-strip');
  for (const [label, count] of [['2+ min earlier', earlier], ['Under 2 min', steady], ['2+ min later', later]]) {
    const row = element('li', '');
    row.append(element('b', number(count)), element('span', label));
    split.append(row);
  }
  const details = element('details', '');
  details.append(element('summary', 'How we compare estimates'),
    element('p', 'We compare the first and last estimates for the same bus at the same stop during each sampling period. We include forecasts for the next 30 minutes. One bus may appear at several stops or in more than one period.', 'fine'));
  panel.replaceChildren(element('p', 'Route '+route+' · Across sampled stops', 'overline'),
    element('h2', 'How often did the estimate change?'), result, split,
    element('p', range+' · '+number(windows)+' sampling period'+(windows===1?'':'s')+'. These changes can’t tell us when a bus arrived.', 'fine'),
    details);
  panel.hidden = false;
}
