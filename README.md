# Transit Receipt

Explore recorded bus departures in Winnipeg and Edmonton. Compare saved arrival estimates with later vehicle sightings at selected stops in Halifax and Langley.

Open https://coolcode.ca/transitreceipt/.

Each build opens with a dated stop example from the recent dashboard. When a saved prediction has a later vehicle sighting, the page links both archive receipts and opens the matching visit in the timing graph. The example uses the agency’s local time zone. The table and date picker use local stop time. Original timestamps remain available in UTC. The browser loads a compact catalogue and one stop-day at a time across the full archive. The older 14-day dashboard download remains available.

<!-- coolcode:guide -->
Try How early or late was my bus? At Halifax stop 6107 on December 4, 2026, ten visits had a matched timetable, a sighting and a prediction saved 5 to under 10 minutes ahead. Select the leftmost bar to inspect the three sightings at least three minutes earlier than predicted. Switch to Timetable for the same ten visits. Stripes mark possible trip starts.
Open Compare cities to see how bus departures changed in Winnipeg and Edmonton over the same months. Try a year earlier, then choose a Winnipeg route and switch between weekdays and weekends. A trip can produce several stop records. Edmonton measures selected timing points and does not publish the sample size.
Open a recent trip to see saved service alerts beside the vehicle sighting. Langley comparison downloads include the TransLink notice. Expand the full agency list to investigate other disruptions. Try the TransLink development cost charge calculator. Change a hypothetical building near Carvolth from 29 to 30 square metres per apartment and see how a qualifying exemption affects the developer’s total. Open a sampled Halifax or Carvolth Exchange stop. Compare the agency’s predicted arrival and the first saved vehicle sighting against the same scheduled arrival. A bus seen near a terminal may still be waiting. The report cannot establish when passengers boarded or when the bus left. Expand saved predictions for individual times or choose a sighting in the daily graph.
Try Route monitor, choose Montréal and enter 55. Compare scheduled trips across seven days and check the saved stop predictions. Select London to search street names in service notices. Explore the World map by place or choose two towns in England timetables. One published file may cover several routes, so check the source for a direct connection. The separate Canadian transit-feed directory searches MobilityData catalogue entries by provider and community. The catalogue status is not a live availability check, and each agency sets the terms for its underlying feed. Choose a window around the timetable to count early, nearby and late sightings once per comparable visit.
Open Finland trains, choose Tampere and follow a train through its route. Change the timing window to see how many recorded arrivals fall inside it. The striped bars show estimates.
In Missed connection, try Late arrival. A four-minute delay takes the wait from two to thirteen minutes. The bus you catch leaves fifteen minutes later. Replace the example with your own times or start with a vehicle sighting.
<!-- /coolcode:guide -->

## [How early or late was my bus?](https://coolcode.ca/transitreceipt/?agency=halifax&entity=halifax%3A6107&day=2026-12-04&bin=0#errors)

The paired chart uses the whole local stop-day, independent of the saved time and the separate schedule tolerance. Pick a lead time, then narrow by stop sequence and scheduled half hour. Changing the lead or sequence resets the half hour. The chart link preserves the day, filters, reference and selected bar. Filters run locally on the existing stop-day JSON. Following or sharing the link includes those public settings in its URL. Only Halifax and Langley have these receipts. The Winnipeg and Edmonton monthly figures cannot supply this distribution.

Use the first retained sighting for each agency, trip, service date, start time, stop and sequence. Lead equals predicted time minus capture time. Keep only forecasts saved before the sighting, including each lower lead limit and excluding each upper one except 30 minutes. Choose the latest eligible capture per visit, breaking ties by the largest receipt ID. Require a timetable on the chosen prediction and a single consistent scheduled time across the visit. The selection notes separate missing later sightings, visits outside the lead range and missing or conflicting schedules. A capture spanning midnight belongs to its local save date. Sequence 1 suggests a possible trip start. Other sequence numbering can hide starts, and a bus can wait at a terminal before passengers board.

Subtract prediction or schedule from the same sighting in seconds. Negative means earlier. Zero requires equality to the second. Each side groups gaps under one minute, one to under three minutes and at least three minutes. The chart reports minutes and linearly interpolates quartiles at fractions of the distance between the first and last sorted ranks. Compare absolute gaps before rounding and count equal gaps separately. The archive is a sparse sample, insufficient to score a route.

In the [December 4 stop-day data](https://coolcode.ca/transitreceipt/data/days/halifax-6107-2026-12-04.json), 12 of 278 visits had later sightings. In the default lead range, 30 eligible forecasts reduce to 10 paired visits. The median sighting was 65.5 seconds earlier than predicted. The prediction was closer five times, the schedule four times and one pair tied. For a late example, [open the rightmost bar at Water Street Terminal](https://coolcode.ca/transitreceipt/?agency=halifax&entity=halifax%3A8435&day=2026-12-05&lead=0&bin=6#errors). The sighting for trip 4691834 was 3 minutes 21 seconds after the prediction. Choose the trip to inspect its times, timetable version, source receipts and connection calculator.

Lead ranges and computation live in `web/errors-model.mjs`. After changes run the existing tests and offline build below, then install `tests/browser-requirements.txt` and Chromium and run `python3 tests/browser_smoke.py`. Publish on main. There is no extra collection or credential step.

## [Compare cities](https://coolcode.ca/transitreceipt/?view=compare)

Which share of recorded bus departures fell between one minute early and five minutes late? Choose a shared calendar month and a second reference month. The two cards show percentage-point changes within each city. The full Edmonton history also shows months without Winnipeg observations. A blank bar is missing information.

The [City of Edmonton bus on-time series](https://data.edmonton.ca/d/sfwk-p9kr) publishes monthly fractions for bus trips at timing points. The [keyless JSON resource](https://data.edmonton.ca/resource/sfwk-p9kr.json) supplies the reporting period and proportion. Convert the proportion to a percentage. The source supplies neither a trip count nor separate early and late counts. Contains information licensed under the [Open Government Licence – Edmonton](https://data.edmonton.ca/stories/s/Open-Government-Licence-Edmonton/msh8-if28/).

The [Winnipeg Transit archive](https://data.winnipeg.ca/d/cymk-nyei) has a [keyless file directory](https://data.winnipeg.ca/resource/cymk-nyei.json). Monthly ZIPs contain GPS departure logs. A positive deviation means early. Above 60 seconds counts as early, below −300 counts as late and both boundary seconds are inside the window. Count each usable stop departure once. Weight the system share by the number of departures. A bus can contribute many stops. Rows missing usable deviations or outside the local month are excluded. GPS and transmission errors may remain. Contains information licensed under the [Open Government Licence – Winnipeg](https://data.winnipeg.ca/open-data-licence).

For the Winnipeg breakdown, route numbers and the first recorded route name in each monthly file identify the service. Saturday and Sunday are weekend days. The local scheduled time determines the band beginning at 00:00, 06:00, 10:00, 15:00 or 19:00. Comparing stop-level records with a timing-point series cannot establish a system ranking. No arrival predictions, Halifax or Langley sightings, or missed-connection assumptions enter either percentage.

The existing hourly collection calls scripts/performance.py through scripts/world.py. Each due check refreshes Edmonton and adds the latest missing common Winnipeg month. The job checks daily during historical backfill and weekly once caught up. It downloads at most one Winnipeg month per check. The archive is validated against source row counts, day totals and route totals before publishing. A failed check leaves the previous edition in place. The independent data/world/performance.json has a UTC checked timestamp. Only monthly aggregates and route labels are committed. No new credentials are needed. The visitor loads that file on opening the tab and all filtering stays local. Shared URLs contain the month, reference month, chart range and optional route, day group, metric and time slot.

## [Missed connection](https://coolcode.ca/transitreceipt/?view=connection)

Compare the scheduled transfer with your actual journey. Enter local arrival and departure times and one walk or boarding allowance in whole minutes. If you missed the first bus, use the departure you eventually caught for the final time. The calculation treats being ready at the departure second as catching that bus. Try moving the arrival one minute either way or jumping to the last arrival that would make the connection.

The scheduled wait runs from scheduled arrival plus walk until planned departure. Actual waiting runs from actual arrival plus walk to the departure caught. Extra waiting equals actual wait minus scheduled wait. Departure delay instead compares the actual departure caught with the scheduled one. The difference between these measures is the incoming arrival delay. A negative difference means less waiting or an earlier departure. A plan with no viable transfer or two missed departures requires corrected input.

Choose a saved stop trip with a timetable and a later sighting, then use the button next to that trip to import its arrival times. The sighting is a proxy. The walk, first departure and later departure are editable assumptions. The archive cannot tell us if anyone boarded. Calculations stay in the tab. Time differences use one local clock, each interval under 12 hours, including trips across midnight. Avoid clock changes. No new provider, schedule or credential is needed.

Edit the examples in web/connection-model.mjs or the default walk, buffer and service interval on fromReceipt. Run the test commands below and publish on main.

## Langley data

Some of the data used in this product or service is provided by permission of TransLink. TransLink assumes no responsibility for the accuracy or currency of the Data used in this product or service.

The mixed explorer, stop pages, CSV and downloaded receipts carry the [TransLink section 6 notice](https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/terms-of-use). For older Langley receipts, the build adds only `source_notice` to published copies. The tracked originals, identifiers and source checksums stay unchanged.

## TransLink funding

[Explore development charges](https://coolcode.ca/transitreceipt/development-charges/). A shared link stores project assumptions in its query. The calculation runs in the browser and assumes the applicable authority confirms the example’s eligibility, classification and floor area. Values cover the TransLink charge alone. The dated accounts distinguish contributions from recognized revenue.

Review the linked bylaw register each January and the accounts on publication. Update web/development-charges/model.mjs, page examples, sources, date, tests and catalogue quiz together. The page labels the 2026 edition as historical in later years and the build prints a review reminder. Hourly bus collection cannot refresh a bylaw.

## Service alert history

[Browse saved service alerts](https://coolcode.ca/transitreceipt/?agency=halifax#service-history) by agency and capture time. Search notice text, stop and feed route IDs. The optional bus filter finds example visits at sampled stops and prefers a vehicle sighting. Each window considers one example time per trip and stop, so the examples are illustrative. The downloadable snapshot retains the full selected notice list.

Once per sampling window the collector reads the [Halifax Transit alerts](https://gtfs.halifax.ca/realtime/Alert/Alerts.pb) and the [TransLink service alerts feed](https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/gtfs/gtfs-realtime) where configured. A full feed issued within 24 hours is saved separately with its hash, issue time, capture time, selected English text, periods and restrictions. Each new prediction references its window’s snapshot. The archive retains revisions, including empty feeds. An unavailable feed leaves the bus sampling intact.

The trip view checks the first later sighting, falling back to the prediction. It matches any complete selector with all its stated fields and an applicable period (inclusive start, exclusive end, unbounded where omitted). Unresolved selectors remain in the agency list. The list may include planned work. A match gives context only. Sampling can miss short notices, and older receipts have no retroactive alert coverage.

## Finland trains

[Open the Tampere board](https://coolcode.ca/transitreceipt/?view=finland&station=TPE). Opening this tab asks [Fintraffic / digitraffic.fi](https://www.digitraffic.fi/en/railway-traffic/) for the passenger station list and one current board. The board defaults to Helsinki when no station is specified. Load trains or choose a shortcut to request a new board. Other controls run locally. The station link preserves the station and direction, and shows current trains when reopened. Times use Europe/Helsinki even across midnight.

The keyless browser client identifies itself with the Digitraffic-User header. It uses [station metadata](https://rata.digitraffic.fi/api/v1/metadata/stations) and the [station timetable endpoint](https://rata.digitraffic.fi/api/v1/live-trains/station/TPE?arrived_trains=15&arriving_trains=15&departed_trains=15&departing_trains=15&train_categories=Commuter,Long-distance). Requests cover recent and upcoming passenger trains in both directions. The result is a changing local sample. No polling, archive or repository credentials are used for these boards.

© Fintraffic / digitraffic.fi, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [terms](https://www.digitraffic.fi/en/terms-of-service/). CoolCode filters for commercial stops, converts timestamps, computes signed seconds against the schedule and counts recorded calls within a symmetric inclusive window. Cancellations, estimates and timetable-only rows are excluded from that count. Endpoints of each trip remain visible in either direction. Differences in sampling and stop evidence preclude treating the Canadian and Finnish counts as equivalent performance measures.

## Additional transit networks

The [route monitor](https://coolcode.ca/transitreceipt/?view=routes) uses the existing hourly Pages schedule. It keeps seven days of route counts or service status and the latest detail for each city. Initial samples can be closer together. One reading is one check, never an estimate of continuous service or punctuality. A missing vehicle report is unknown. The Canadian stop-level receipts remain a separate archive.

- [Montréal](https://coolcode.ca/transitreceipt/?view=routes&city=stm) and [Gatineau](https://coolcode.ca/transitreceipt/?view=routes&city=sto) compare static GTFS trip counts by agency service day, including trips after midnight. Each route has its first saved forecast per stop within the hour after the update. A reported delay belongs to that prediction. [STM](https://www.stm.info/a-propos/documents-donnees/donnees-ouvertes) data used under CC BY 4.0. [STO terms](https://sto.ca/en/business/developer-space-open-data/terms-of-use-stos-open-data-and-api-key/). Each saved city file contains the publisher credit and source times.
- On the Montréal tab, filter for **With occupancy reports** or **Standing room or full**. Bars count distinct buses in each [GTFS Realtime occupancy category](https://gtfs.org/documentation/realtime/reference/#enum-occupancystatus) at the saved time. Missing readings stay unknown. Estimates do not predict a seat at a particular stop. The collector checks STM positions and trip updates separately and credits the source used for each, including a Transitland fallback when needed. Vehicle IDs are discarded before saving.
- [New York](https://coolcode.ca/transitreceipt/?view=routes&city=nyc) counts distinct recent vehicle reports by route and direction via [MTA Bus Time](https://bustime-classic.mta.info/wiki/Developers/GTFSRt). CoolCode stores no vehicle identifiers in these summaries.
- [London](https://coolcode.ca/transitreceipt/?view=routes&city=london) compares [TfL](https://api.tfl.gov.uk/) bus, Tube, Overground, DLR, Elizabeth line and tram status messages. Several notices may apply to one line. Powered by TfL Open Data.

## Weekly directory checks

The [world map](https://coolcode.ca/transitreceipt/?view=networks) combines paginated Mobility Database API feed records with its public feeds_v2.csv by feed identifier. Centres of geographic extents may lie away from stops. Land outlines adapted from [Natural Earth](https://www.naturalearthdata.com/) 1:110m, public domain. [Transitland](https://www.transit.land/terms) supplies country aggregates by distinct operator and basic route type. Operators can serve multiple places and modes. The two catalogues have different coverage. Counts do not measure frequency or ridership.

[England timetables](https://coolcode.ca/transitreceipt/?view=england) indexes published Bus Open Data Service timetable file metadata, including line labels, localities and file dates. Contains public sector information licensed under the Open Government Licence v3.0. Check dates, direction and transfers on the underlying timetable before travelling.

The weekly collector also refreshes the Canadian directory from MobilityData's CC0 feed catalogue. For an offline rebuild of just that directory use `python scripts/refresh_feeds.py --file feeds_v2.csv`. Individual agencies set terms for their feeds.

## Configure the additional sources

In GitHub Actions secrets set `MTA_BUS_TIME_API_KEY`, `TFL_API_KEY`, `BODS_API_KEY`, `MOBILITY_DATABASE_REFRESH_TOKEN`, `TRANSITLAND_API_KEY`, `STO_GTFS_RT_PUBLIC_KEY` and `STO_GTFS_RT_SECRET`. For STM set `STM_API_KEY` to the developer subscription key for GTFS-RT. The collector tries `STM_CLIENT_ID` only when no dedicated key is configured. The direct endpoint requires an apiKey header. No client secret is sent. If the gateway rejects it or the source is stale, Transitland is used where available and credited in the display.

The hourly workflow runs `python scripts/world.py` before the Canadian stop samples. Directory pages and Québec schedules refresh after seven days. Failed requests retain the earlier working edition. Check `web/data/world/status.json` for individual timestamps. Main-branch manual dispatch also runs the collections. Opening a page or using a filter never calls a private API. Use the existing package list and build steps below. Publish selected, validated comparison JSON alongside the stop receipts.

## Collection

Queued collectors check out main when they start. If main advances during collection, the publisher retries once on top of the newer commit. It adds missing validated receipts, skips byte-identical duplicates and keeps the status with the later check time. Pages rebuilds from that combined archive. Different bytes at one immutable path, invalid remote status or incompatible reports for the same instant stop the retry. When a push fails, the workflow retains a binary patch of the validated public receipts and collection status for 30 days in the failed run’s `validated-receipts` artifact. Download it into a clean checkout, inspect it with `git apply --stat`, then use `git apply --check` before applying. If the status file has moved on, apply only missing archive files with `git apply --include='archive/*'` and keep the newer status. Run the archive tests and build before publishing recovered data. A later failed push still requires reviewing the patch.

Halifax is enabled immediately without a key. Selected stop IDs are listed in `config.json`: Barrington/Duke, Spring Garden/South Park, Water Street Terminal, and one bay at each of Mumford and Bridge terminals. This is a selected-stop sample, not comprehensive coverage.

The published archive includes Langley. To enable Langley in another deployment, add the repository Actions secret **TRANSLINK_API_KEY** using your TransLink developer key, then run the workflow. The collector resolves Carvolth Exchange platform stops from TransLink’s current static GTFS. It never writes the key into receipts, the site, or logs. Do not paste a key into public configuration.

The collector keeps predictions 30 seconds to 30 minutes ahead. Feed timestamps must be no more than five minutes old; vehicle reports no more than two minutes old. Matching requires agency, trip ID, explicit service date, trip start time, stop ID and stop sequence.

Outcome evidence is either an explicit `STOPPED_AT` report or a vehicle within 60 m of the stop travelling at most 1.5 m/s with a supplied speed. The earliest retained sighting after a prediction capture is used. GPS encounters are estimates, not confirmed arrivals or door openings. Traffic signals, dwell time and missing data can affect them. Predictions for cancelled/skipped/no-data events are excluded when marked at capture. Later cancellations do not retroactively erase the earlier prediction; it remains unmatched unless an encounter is actually recorded.

Minute polling in short hourly windows misses many arrivals. A missing result does not mean the bus did not arrive. For sustained monitoring, run the same script on a server at the allowed provider cadence and commit new receipts before publishing.

Schedule: **Hourly at minute 13, with ten samples one minute apart (UTC)**. GitHub schedules are best effort, not a precise timer. Scheduled and manual runs collect; code pushes and pull requests only validate/build the saved archive.

```sh
python3 -m pip install -r requirements.txt
python3 scripts/collect.py --samples 10 --interval 60
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/build.py
```

The default build is offline. Collectors validate before saving; failed collection does not replace the good deployment. All dated normalized receipts are permanent tracked files under `archive/YYYY-MM/*.json.gz`. Each includes the capture time, source URL, SHA-256 of the downloaded response, selected values and provenance. These files preserve the selected data, not necessarily the full upstream response. Identical receipts deduplicate; old receipts are never overwritten. No Zenodo configuration is needed.

For monitoring, `data/status.json` publishes the collector’s check time and provider results, the latest capture time, and the total saved receipt count from the same build as the dashboard.

The dashboard loads the most recent 14 days of captures. Older receipts remain downloadable through `data/archive.json` and retained in Git history. The archive is the durable record; Actions artifact retention is unrelated. Observation revisions remain in their dated source receipts; the dashboard uses the latest reading (or earliest stop encounter for transit). CSV export covers the selected receipt and filter. JSON and individual compressed receipt downloads preserve source links.

## Interpretation

A blank score means outcomes are missing, not zero error. A selected receipt's mean absolute difference is the mean of absolute matched differences; signed bias retains direction. Different receipts can refer to the same outcome, so points across receipts are not independent events. Live lead time is measured from capture to target.

## Publishing and monitoring

The main workflow checks models, collection logic, the static builder and browser behaviour, then commits new source receipts before deploying. Set repository Pages source to **GitHub Actions**. PRs cannot collect, commit or deploy. No Cloudflare Worker changes are required.

Optionally add an Actions secret **HEALTHCHECKS_PING_URL**. Scheduled/manual collection sends start/success/failure pings; the collector itself does not send email or accuracy reports. Match the Healthchecks schedule to the cron above and allow enough grace for GitHub queue delays (90 minutes is reasonable). A success ping confirms archive collection and commit; it does not certify forecast accuracy or Pages deployment.

The ten-minute transit sample requires a grace period longer than its execution time. Optional monitoring is inactive without the secret. The site reports the last successful collection and marks it overdue when stale.

## Privacy

The archive and directories load saved public data collected by GitHub Actions. Opening Finland trains contacts Fintraffic from the visitor’s browser and sends the selected public station code, with no credentials or referrer. Typed text, filters and CSV export stay in the browser. The shared CoolCode counter records aggregate page opens without filter values.

## Sources and attribution

Halifax source: https://www.halifax.ca/transportation/halifax-transit/transit-technology/general-transit-feed-gtfs

Contains information licensed under the Open Government Licence — Halifax.

TransLink developer registration and terms: https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources

GTFS-Realtime reference: https://gtfs.org/documentation/realtime/reference/

## Software

Application code is MIT licensed. Upstream datasets retain their original licences. Browser screenshots are saved as seven-day CI artifacts; all data receipts remain in the repository.

<!-- schedule-reliability -->
## Schedule reliability

Public GitHub repositories can have scheduled workflows disabled after 60 days of inactivity. A separate weekly [schedule guard](.github/workflows/schedule-guard.yml) calls GitHub's enable-workflow API for an explicit list of refresh workflows and itself. It can restore workflows disabled for inactivity, preserves manually disabled workflows, and runs independently of collection failures.

The separate schedule guard remains a mitigation, not a scheduling guarantee. The independent [CoolCode refresh watchdog](https://github.com/jsdyer/jsdyer.github.io/blob/main/services/refresh-watchdog/README.md) is maintained in GitHub and uses the generated workflow and freshness registry; do not maintain another target list here. Using it requires installation on a Linux server and GitHub credentials with access to this repository. A generated target does not prove that a private server has adopted it; verify the installed service's report. The guard does not collect data, create dummy commits or change source/check timestamps. Successful collection and published data freshness still need monitoring.
<!-- /schedule-reliability -->

TransLink public route numbers come from routes.txt at collection time. The versioned fallback in config.json covers five IDs in earlier receipts during that schedule’s service dates. The original route ID stays visible. Collection status includes aggregate counts of vehicle reports, reports naming sampled stops, and qualifying encounters. These count samples and may include repeated vehicles.

## Timetables and early or late comparisons

The saved time is when the collector captured an estimate. Both the prediction and timetable use the arrival field. A GPS encounter means the vehicle reported a speed of at most 1.5 m/s within 60 m of the stop. The other accepted signal is an explicit STOPPED_AT report. Neither provides a departure time.

For example, on December 6, 2026 at Halifax Bridge Terminal Bay 1 the 09:20:14 receipt predicted Route 55 at 09:27:52 against a 09:27:00 timetable. Bus 3316 qualified as a GPS encounter at 09:20:48. That places the sighting 6 min 12 sec before schedule and the prediction 52 sec after it. Route 62 on that receipt had no matching sighting.

The main chart subtracts the scheduled arrival from each time. The expanded prediction history compares the sighting with each saved estimate. Without a sighting, only predicted differences from schedule are shown. Zero means equality to the second. No agency punctuality threshold is assumed.

Static GTFS joins require a matching route, trip, service date (including exceptions), stop and sequence. Frequency trips, explicit trip start times and ambiguous stop times are skipped. GTFS clocks can exceed 24 hours and are measured from service-day local noon minus twelve hours. Approximate timepoints are labelled. New receipts retain the schedule version and ZIP checksum where matched. The dated retrospective references under timetables/ use the December 4, 2026 official feeds for older receipts through the capture cutoff in each file. These may reflect revisions and older records lack some service flags. Reproduce a reference with python scripts/timetable.py AGENCY ORIGINAL_ZIP YYYY-MM-DD against the corresponding archive revision. Preserve the historical files when feeds change.

The stop directory at stops/ lists local capture dates. Each trip-stop visit counts once per date. Conflicting timetable times and missing comparisons are excluded from the median and the early, exact and late counts. A visit captured on two dates can appear on both. The full archive and the older 14-day download remain available.
