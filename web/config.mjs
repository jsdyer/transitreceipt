export default {
  "kind": "transit",
  "unit": "min",
  "accent": "#334db4",
  "tint": "#e8ecfb",
  "staleHours": 4,
  "text": {
    "eyebrow": "ARCHIVED BUS PREDICTIONS",
    "entity-label": "Agency / stop",
    "bias-help": "Positive = sighting later than the estimate",
    "mae-label": "Average size of the gap",
    "bias-label": "Average signed difference",
    "cadence": "The collector aims for ten one-minute samples each hour. It misses many arrivals between samples.",
    "observed-heading": "First stop sighting",
    "target-heading": "Route and trip",
    "difference-heading": "Sighting − prediction",
    "obs-legend": "Stop sighting",
    "matched-help": "Predictions linked to a later stop encounter"
  },
  "method": [
    "Zero means the sighting and the reference time agreed to the second. A negative bar means earlier and a positive bar means later. This comparison uses no agency grace period. A vehicle report shows where a bus was. At a terminal it may be waiting. We cannot infer boarding or departure times.",
    "Timetable comparisons require a matching route, trip, active service date, stop and stop sequence in the static GTFS. Some older receipts use a separately dated schedule. A sighting is only a proxy for arrival. If none was saved, we can only compare the estimate to the timetable.",

    "This archive holds forecasts for selected Halifax stops and older estimates for Carvolth Exchange in Langley. The Vancouver bus page now compares GPS positions with scheduled stops across Metro Vancouver. One receipt holds the predictions saved together for one stop. A trip, service date, start time, stop and stop sequence identify each visit.",
    "A Halifax sighting requires a fresh vehicle report. We accept an explicit STOPPED_AT status or a GPS report within 60 metres of the stop at 5.4 km/h or less. The latter is labelled GPS encounter. Neither is an exact door-opening timestamp: a nearby traffic signal or a long dwell can affect the comparison.",
    "Only sightings after the receipt was captured can match it. The earliest retained sighting is used. Missing vehicles, feed gaps and cancelled or skipped stops are not counted as successful arrivals. A disappearing prediction is never treated as an observation.",
    "Minute polling during short hourly windows misses many arrivals and can introduce delay in the first sighting. These are sampled comparisons, not an agency-wide punctuality score. The archive keeps unmatched predictions too.",
    "Contains information licensed under the Open Government Licence — Halifax. TransLink collection uses its Open API terms. The API key stays in GitHub Actions and is never published or requested from visitors.",
    "For TransLink, the original route ID is a feed identifier. Where available, we show the public route number from the static schedule. Older receipts use the 26SEP_20261204 schedule within its service dates. Unresolved IDs stay labelled."
  ],
  "sources": [
    {"label":"Browse stop histories and daily comparisons","url":"./stops/"},
    {"label":"Halifax public schedule data (GTFS ZIP)","url":"https://gtfs.halifax.ca/static/google_transit.zip"},
    {"label":"TransLink public schedule data (GTFS ZIP)","url":"https://gtfs-static.translink.ca/gtfs/google_transit.zip"},
    {"label":"Canadian transit open data directory","url":"./feeds/"},

    {"label":"B.C. Pacific time stays at UTC−7 from March 2026","url":"https://news.gov.bc.ca/releases/2026AG0013-000209"},
    {
      "label": "Halifax GTFS and real-time data",
      "url": "https://www.halifax.ca/transportation/halifax-transit/transit-technology/general-transit-feed-gtfs"
    },
    {
      "label": "GTFS-Realtime field definitions",
      "url": "https://gtfs.org/documentation/realtime/reference/"
    },
    {
      "label": "TransLink developer registration",
      "url": "https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources"
    },
    {
      "label": "Repository setup and collection scope",
      "url": "https://github.com/jsdyer/transitreceipt#collection"
    }
  ],
  "chartCaption": "Each point is a predicted stop visit. Dots are later vehicle encounters, not confirmed door-open arrival records.",
  "tableNote": "Sightings are estimates; repeated forecasts of the same visit are not independent arrivals.",
  "id": "transitreceipt"
};
