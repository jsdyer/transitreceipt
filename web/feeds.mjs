export function matchesFeed(feed, query, includeInactive) {
  const value = query.trim().toLocaleLowerCase('en-CA');
  return (includeInactive || feed.status === 'active') && [feed.provider, feed.municipality, feed.province, feed.type, feed.id].some(field => String(field || '').toLocaleLowerCase('en-CA').includes(value));
}

async function initialise() {
  const query = document.getElementById('feed-query');
  const all = document.getElementById('feed-all');
  const status = document.getElementById('feed-status');
  const results = document.getElementById('feed-results');
  if (!query || !all || !status || !results) return;
  try {
    const response = await fetch(new URL('./data/feeds.json', import.meta.url));
    if (!response.ok) throw new Error('Data unavailable');
    const data = await response.json();
    function render() {
      const hits = data.records.filter(feed => matchesFeed(feed, query.value, all.checked));
      status.textContent = `${hits.length} matching feeds. Showing up to 50.`;
      results.replaceChildren();
      for (const feed of hits.slice(0, 50)) {
        const item = document.createElement('li');
        const strong = document.createElement('strong'); strong.textContent = feed.provider;
        const detail = document.createElement('span'); detail.textContent = ` — ${feed.municipality}, ${feed.province} · ${feed.type} · ${feed.status} · ${feed.id}`;
        const source = document.createElement('a'); source.href = /^mdb-\d+$/.test(feed.id) ? `https://mobilitydatabase.org/feeds/${encodeURIComponent(feed.type)}/${encodeURIComponent(feed.id)}` : data.source; source.textContent = ' View catalogue source';
        item.append(strong, detail, source);
        if(feed.provider==='Société de transport de Laval'&&feed.status==='active'){
          const board=document.createElement('a');
          board.href='../?agency=laval';board.textContent='Laval departures and saved updates';
          item.append(' · ',board);
        }
        results.append(item);
      }
    }
    query.addEventListener('input', render); all.addEventListener('change', render); render();
  } catch { status.textContent = 'The feed catalogue could not be loaded. Reload the page to try again.'; }
}
if (typeof document !== 'undefined') initialise();
