// Reject incomplete days instead of silently incorporating them into a rate.
// Dates refer to checks of this route, not the most recent network download.
export function routeDays(network, route) {
  const key = String(route).replace(/^0+(?=\d)/, '');
  const result = [];
  for (const date of Object.keys(network?.days || {}).sort().reverse()) {
    const row = network.days[date]?.[key];
    if (row === undefined) continue;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(Date.parse(date)) ||
        new Date(date).toISOString().slice(0,10) !== date) return [];
    if (!Array.isArray(row) || row.length !== 4 ||
        row.some(n => !Number.isSafeInteger(n) || n < 0)) return [];
    const [windows,earlier,steady,later] = row;
    const total = earlier + steady + later;
    if (!windows || windows > total || !Number.isSafeInteger(total)) return [];
    result.push({date, windows, earlier, steady, later, total});
  }
  return result;
}

function combine(days) {
  if (!days.length) return null;
  const sum = key => days.reduce((total, row) => total + row[key], 0);
  return {windows:sum('windows'), earlier:sum('earlier'), steady:sum('steady'),
    later:sum('later'), total:sum('total'), from:days.at(-1).date, to:days[0].date};
}

export function networkSummary(network, route) {
  return combine(routeDays(network, route));
}

const number = n => n.toLocaleString('en-CA');
const day = d => new Date(d+'T12:00:00Z').toLocaleDateString('en-CA', {
  timeZone:'UTC', month:'short', day:'numeric', year:'numeric'
});

export function showLatestChecks(panel, network, route, code, routeBreakdown) {
  const [latest] = routeDays(network, route);
  panel.replaceChildren();
  const where = /^\d{5}$/.test(code) ? 'stop #'+code : 'this stop';
  const limit = element('p','We don’t have actual departure times for '+where+', so we can’t tell if your bus left late.', 'sample-limit');
  if (latest) {
    panel.append(element('p','Our checks · Route '+route+' · '+day(latest.date),'overline'));
    const result=element('p','');
    result.append(element('strong',number(latest.later)+' of '+number(latest.total)),
      ' arrival estimate'+(latest.total===1?'':'s')+' across the route moved at least 2 minutes later between checks.');
    panel.append(result,limit);
    if (routeBreakdown) {
      const details=element('a','See how estimates changed ↓');
      details.href='#moves';
      panel.append(details);
    }
  } else {
    panel.append(element('p','Is my bus running late?', 'overline'),limit);
    if (network!==undefined) {
      panel.append(element('p',network?'No recent estimate comparisons for this route.':'We couldn’t load the recent estimate comparisons.','sample-limit'));
    }
  }
  panel.hidden=false;
}

function element(tag, text, cls='') {
  return Object.assign(document.createElement(tag), {textContent:text, className:cls});
}

export function showNetworkMoves(panel, network, route) {
  const days = routeDays(network, route);
  const summary = combine(days);
  if (!summary) return;
  const picker = element('select','');
  picker.id = 'move-day';
  const choice = element('label','Checks from','sample-picker');
  choice.append(picker);
  for (const row of days) picker.add(new Option(day(row.date), row.date));
  if (days.length > 1) picker.add(new Option('All sampled days', 'all'));
  const result = element('div', '', 'sample-detail');
  result.setAttribute('aria-live','polite');
  const showDay = () => {
    const row = days[picker.selectedIndex] || summary;
    const {windows, earlier, steady, later, total} = row;
    const period = row.date ? day(row.date) : day(summary.from)+' – '+day(summary.to);
    const split = element('ul', '', 'change-strip');
    for (const [label, count] of [['2+ min earlier', earlier], ['Under 2 min', steady], ['2+ min later', later]]) {
      const cell = element('li', '');
      cell.append(element('b', number(count)), element('span', label));
      split.append(cell);
    }
    result.replaceChildren(element('p', number(total)+' arrival estimate'+(total===1?'':'s')+' compared across Route '+route+'.'),
      split, element('p', period+' · '+number(windows)+' sampling period'+(windows===1?'':'s'), 'fine'));
  };
  picker.onchange = showDay;
  showDay();
  const details = element('details', '');
  details.append(element('summary', 'How we compare estimates'),
    element('p', 'We aim to sample TransLink’s real-time feed for about 10 minutes each hour. We compare the first and last estimates for the same bus and stop during that period, looking up to 30 minutes ahead. One bus can count at several stops or in several periods. Some checks may be missed.', 'fine'));
  panel.replaceChildren(element('p', 'Route '+route+' · Across sampled stops', 'overline'),
    element('h2', 'How often did the estimate change?'),
    element('p','If TransLink changes 8:00 to 8:03, the estimate moved 3 minutes later. The bus could still arrive at a different time.','fine'),
    choice, result, details);
  panel.hidden = false;
}
