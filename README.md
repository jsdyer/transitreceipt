# Transit Receipt

[Transit Receipt](https://coolcode.ca/transitreceipt/) shows how often buses ran on time and when they were busiest. Choose Winnipeg for departures by route, time of day and month, or Edmonton for citywide trends. Choose [Vancouver for TransLink buses across the region](https://coolcode.ca/transitreceipt/?agency=translink) or [Halifax](https://coolcode.ca/transitreceipt/?agency=halifax) to see published route results alongside the timetable for a particular stop. Choose [Laval](https://coolcode.ca/transitreceipt/?agency=laval) for STL timetables and a dated sample of estimates, service alerts and bus GPS readings. The date and definition of on-time service differ by agency.

Search Halifax Transit across the bus network. CoolCode saves a dated window of arrival estimates and GPS readings across the network and keeps a longer forecast archive for seven Halifax stops. The older Carvolth Exchange archive in Langley remains available. Across Metro Vancouver we now record a GPS time near the scheduled stop and keep forecast changes separately. The feed does not give the calculation behind each estimate. The timetable comes from the agency's static GTFS arrival field. A vehicle position can confirm a bus was nearby without telling us exactly when it arrived or left. Neither a missing report nor repeated forecasts prove the bus was late, on time or cancelled.

[Route 555 on December 10](https://coolcode.ca/transitreceipt/?agency=translink&entity=translink%3A11799&day=2026-12-10&receipt=2f7263b1b042324ea713&target=15496655%7C20261210%7C%7C11799%7C1#explorer) illustrates why. At 6:58:14 am TransLink’s estimate was 6:59:21 am, 21 seconds after the 6:59 am timetable. The actual arrival is unknown. Expand “What did the estimate mean?” for the exact times. The optional archive includes the old stop and date selectors, service notices, comparisons and downloads. Times use the local stop clock.

<!-- coolcode:guide -->
Open VIA Rail to compare national punctuality and passenger counts for the same quarter across years. Switch to the year to date, choose a bar for a different year and follow a figure back to the page in VIA’s report.
Choose Vancouver and search for a bus route, stop number or street. Try the 99 to UBC, R1 in Surrey or the 555 at Carvolth Exchange. Choose a departure to see how long you would wait if you missed it. Compare passenger counts by direction and time of day where available.
In Halifax, search for Mumford or stop 6107. Follow an estimate or GPS example, then compare weekday and rush-hour results. Open the GPS counts in Halifax, Vancouver or Laval to see how many distinct trips had usable readings and how many came within 30 metres of a stop. In Winnipeg, pick a route and see what time of day had the most late departures. In Edmonton, compare the same month across years.
In Vancouver, compare a scheduled time with the first GPS reading within 30 metres of a stop. At the first stop a bus can wait before leaving. GPS cannot confirm an exact arrival or departure.
Open the selected Vancouver route in Fleet Sheet to compare saved vehicle positions. In Halifax, follow the departure link to Halifax Next with your stop, route and date selected. Halifax Next groups trips by service date, so some departures can run past midnight. Both tools open their own data, independent of a selected GPS reading.
In Laval, try route 151 or search for Montmorency. Select a direction and boarding stop to see scheduled departures. The saved STL sample shows estimates, GPS readings and matching service alerts at the time of collection. Check STL for current service.
Open What if I miss this bus? to compare route 3 at Mumford on December 10 with the next scheduled bus. Check unmatched trips before interpreting the single GPS pair. In the separate Toronto disruptions tab, choose 29 Dufferin and January 2025 to see TTC delay codes and counts.
In More transit tools, compare trip IDs in saved GO Transit or OC Transpo reports. Switch to 511 Bay Area or Gotland to compare scheduled trip counts across one historical week.
Open German station lifts and escalators. Select Berlin Hauptbahnhof and check status, then filter for lifts. Search for Gleis to find entries that mention a track. A lift with unknown status needs confirmation.
In Uppsala, Sweden, choose a UL route. Compare each saved departure forecast with the scheduled time at that stop. Select a bar to see which trips account for the biggest differences. These are predictions. Check Gotland separately for a historical timetable comparison.
In Forecast vs schedule, compare Portland arrivals or departures in Helsinki and Stockholm. Sort by largest difference, select Earlier or Later and save the filtered trips as a CSV.
In GPS report age, compare Montevideo with São Paulo, Auckland, Prague, Washington or New South Wales. Switch from all reports to timed positions to see how missing coordinates and measurement times affect the share from the last five minutes. Montevideo uses collection time because the source gives only individual bus timestamps.
Compare Paris Châtelet with Göteborg Centralstation. Filter departures by whether they have an estimate or only a timetable. A gap requires both times. Check the Swiss feed on demand to see how many trip updates include stop information.
<!-- /coolcode:guide -->

## VIA Rail Canada

[VIA Rail](https://coolcode.ca/transitreceipt/via/) compares network-wide results across matching calendar quarters. For example, the [third quarter of 2026](https://coolcode.ca/transitreceipt/via/?year=2026&vs=2025&q=3&scope=quarter) saw 1,303,300 reported passenger trips and 25% on-time performance. A year earlier those figures were 1,256,900 and 33%. That is an eight percentage point drop in punctuality. See [VIA’s third-quarter operating results](https://corpo.viarail.ca/sites/default/files/publications/third-quarter-report-2026/Quarterly-Report_VIA-Rail_Q3-2026_EN.pdf#page=4). These are national aggregates. Check the operator for the status of a specific train.

The first archive uses 43 [VIA quarterly and annual reports](https://corpo.viarail.ca/en/annual-and-quarterly-reports) from 2016 through September 2026. Comparative columns take parts of the series back to 2015. Some older reports lack three-month passenger counts or fourth-quarter punctuality. Missing observations stay blank in the CSV. January through March is both the first quarter and the first cumulative period. October through December and the full year use separate figures from the annual report. We never estimate quarterly rates by averaging or subtracting cumulative percentages. The CSV preserves the selected period, report links and page references.

The monthly workflow checks the report directory on the ninth at 14:43 UTC. It downloads new and moved reports and rechecks the latest five, with a complete review each January and July. Run `python3 scripts/via.py` with curl and Poppler’s pdftotext installed, or add `--all` to recheck every file. The source settings live in `via.json`. The collector checks recent data for missing measures and compares cumulative passenger totals to the quarterly values before replacing `web/via/status.json`. A failed extraction leaves the last complete edition in place. Each changed edition has its own content-addressed JSON file in `web/via/archive/` with the source URLs, PDF digests, page numbers and observations. The regular hourly Pages build picks up committed changes.

## Compare departures

[Try a weekday morning comparison in Winnipeg](https://coolcode.ca/transitreceipt/?city=winnipeg&month=2026-10&route=22&against=BLUE&days=0&slot=1). The main receipt covers the whole selected month. The side-by-side view filters both routes by day group and local time. For an all-routes receipt, the initial comparison is the route with the most recorded departures that month. For an individual route, the initial comparison is all routes, including the selected one. Each recorded stop departure counts separately. A blank rate means the selected period has no records.

In Edmonton, choose another published month. Edmonton reports a citywide rate, so the CSV leaves the counts blank. **Copy link** saves the current comparison in the URL. The optional `against` parameter is a route code or an Edmonton month. For Winnipeg, `days` selects Monday through Friday (`0`) or Saturday and Sunday (`1`). The `slot` values from `0` to `4` start at midnight, 6 am, 10 am, 3 pm and 7 pm. Omitting either filter includes all days or all hours.

In Vancouver, Halifax and Laval, use the example buttons below the search box to look up a route or stop. **Copy timetable link** shares the selected service. **More transit tools** filters the directory locally as you type.

Each city loads its own transit illustration. The artwork and the DM Sans, Space Grotesk and IBM Plex Mono fonts load locally. The font licences are in `web/fonts/`.

## Departure evidence

[Compare Paris and Gothenburg](https://coolcode.ca/transitreceipt/boards/). The hourly sample covers at most the first 80 qualifying departures in the next hour at each selected location. Watch for the original issue time in each city's local time zone. A departure with no scheduled time cannot show a difference. Cancelled trips are excluded. These saved examples are educational and cannot confirm actual travel or passenger counts.

* Paris uses the [Île-de-France Mobilités PRIM stop monitoring API](https://prim.iledefrance-mobilites.fr/fr/apis/idfm-ivtr-requete_unitaire), with the dynamic API token in `IDFM_PRIM_API_KEY`. Contains information from Île-de-France Mobilités PRIM, made available under the [Licence Mobilité](https://prim.iledefrance-mobilites.fr/fr/licences). The licence applies to source information separately from the code. [Paris processing](scripts/paris.py) selects one Métro 4 platform at Châtelet and keeps estimates separate from scheduled times.
* Swedish data from [Trafiklab.se](https://www.trafiklab.se/api/our-apis/trafiklab-realtime-apis/timetables/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Swedish processing](scripts/trafik.py) selects area 740000002 and counts a real-time estimate only when the service marks it as real time. Use `TRAFIKLAB_REALTIME_API_KEY` for this separate product.

Select the departures-only recheck in the main GitHub workflow to retry. Each provider has its own check and last good sample. The API health report includes only fixed status codes and dates.

## Swiss trip updates

[Request a Swiss feed summary](https://coolcode.ca/transitreceipt/swiss/). CoolCode calculates aggregate trip update, cancellation and stop information counts using the [opentransportdata.swiss GTFS-RT feed](https://opentransportdata.swiss/en/cookbook/realtime-prediction-cookbook/gtfs-rt/). The Mobility Worker uses the `SWISS_GTFS_RT_TOKEN` secret and shares a maximum 30-second result. No static timetable joins or GPS tracking. The browser only contacts the Worker after a click. The source edition may change during the week.

## Vehicle position report age

[Compare the six networks](https://coolcode.ca/transitreceipt/signals/). Each check counts position reports in a single feed. It keeps only check and available issue times, status and derived counts. No vehicle identifiers, coordinates, raw feeds or travel histories are saved by this comparison. The build embeds the counts in this page and adds check results to the shared health report.

| Feed | GitHub Actions secret | Coverage |
|---|---|---|
| [Auckland Transport](https://at.govt.nz/about-us/at-data-sources/) | `AT_NZ_API_KEY` | [Realtime](https://dev-portal.at.govt.nz/realtime-api) vehicle locations across transport modes |
| [Golemio PID](https://api.golemio.cz/pid/docs/openapi/) | `GOLEMIO_API_TOKEN` | Prague Integrated Transport, Operátor ICT, a.s. |
| [WMATA](https://developer.wmata.com/license) | `WMATA_API_KEY` | Washington, DC area Metrobus |
| [Transport for NSW](https://opendata.transport.nsw.gov.au/datalicence) | `TFNSW_API_KEY` | NSW buses, displayed in Sydney time |
| [SPTrans Olho Vivo](https://www.sptrans.com.br/desenvolvedores/api-do-olho-vivo-guia-de-referencia/documentacao-api/) | `SPTRANS_API_TOKEN` | São Paulo bus positions |
| [Intendencia de Montevideo · Servicios de Transporte Público](https://api.montevideo.gub.uy/apidocs/publictransport) | `MONTEVIDEO_TRANSPORT_CLIENT_ID` and `MONTEVIDEO_TRANSPORT_CLIENT_SECRET` | [Montevideo bus reports](https://coolcode.ca/transitreceipt/signals/?city=montevideo) |

Montevideo’s **buses** dataset is used under the [Licencia de Datos Abiertos – Uruguay](https://www.gub.uy/agencia-reguladora-compras-estatales/datos-y-estadisticas/datos/licencia-datos-abiertos). CoolCode groups bus reports into counts and percentages and displays local times. The [collector](scripts/montevideo.py) uses one client-credentials exchange and one unfiltered request per check. Both entries in the [health report](https://coolcode.ca/transitreceipt/api-health.json) reflect this paired check. The city limits API requests to ten per minute. The browser never contacts the city.

Auckland Transport and Transport for NSW data are used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). CoolCode calculates the counts and shares. Results are independent and may be delayed or incomplete. The providers do not endorse them. Washington data is used solely within the application.

The hourly workflow sends each GTFS credential as a header only to its provider. SPTrans requires HTTPS login with an application token followed by a session-scoped position request. These two requests share a 70-second deadline. A timeout ends the check without a second login. São Paulo uses the latest report per vehicle prefix across line groups. Its local feed clock has minute precision and uses the closest local date. Under **Actions → Receipts → Run workflow**, choose the position-only check to retry without starting the longer collection. Initial publication checks new feeds. A later routine code push uses the saved results. A successful check confirms a usable response to a request with the key included. Prague also offers public access, so this alone cannot prove token validity. A failed check preserves the last successful sample and flags the provider for review. A complete, empty feed is reported as zero and has no percentage.

For Montevideo, count each bus report once. The city provides UTC measurement timestamps and no overall issue time. We use the start of the check as the reference and leave the issue time blank. We retain the previous sample if a nonempty response has no usable timed positions or the newest one is older than 20 minutes. Other networks use a feed issue time between 20 minutes before and two minutes after collection.

The Canadian stop sampler needs static timetables. TransLink’s ZIP exceeded 30 MB in December 2026, so this download alone has a 64 MB limit. Merged TransLink schedules can omit `feed_info.txt`. Missing date limits come from weekly calendars and added service days. If the publisher omits an edition name, the timetable data uses `unversioned` and retains the ZIP’s SHA-256 fingerprint. If a timetable download fails before sampling, the previous stop receipts keep their dates. The workflow reports a failed collection and still tests and publishes the independently checked position feeds. A failed validation still blocks publication.

Count entries with coordinates in range other than (0, 0), then those with a positive measurement time no more than a minute ahead of the reference. Recent means measured from 300 seconds before the reference through 60 seconds after it to allow clock differences. Divide this count by all reports or just timed positions. For example, six recent readings among ten reports with eight timed positions yield 60% or 75%. These are report counts. They cannot establish fleet size or on-time service.

## Forecast vs schedule

Compare the scheduled time and the estimate for the same stop. Each city has its own dated one-hour window. The board keeps the first eligible stop per trip, then saves the earliest trips by forecast time, up to 100. Route, stop, destination and time-difference filters apply to those saved trips. The CSV follows the filters. Times on the board are local. Searches and exports stay in your browser. The samples cover different parts of each network and cannot establish actual arrival times or rank cities by punctuality.

* [Portland, Oregon](https://coolcode.ca/transitreceipt/forecasts/?city=portland) uses [TriMet* Arrivals v2](https://developer.trimet.org/ws_docs/arrivals2_ws.shtml) at six downtown stops on SW 5th and 6th Avenues and around Pioneer Square. Only boardable arrivals with an estimate qualify. Streetcar and schedule-only entries are excluded. Scheduled times may be interpolated. Data provided as is under the [developer terms](https://developer.trimet.org/appid/registration/).
* [Helsinki](https://coolcode.ca/transitreceipt/forecasts/?city=helsinki) uses [HSL stop times](https://www.digitransit.fi/en/developers/apis/1-routing-api/stops/) at Rautatientori and Elielinaukio. One request asks for up to 60 departures per station. CoolCode filters for updated departures with regular pickup and converts service-day offsets to timestamps. The saved timestamp records retrieval because the API supplies no individual forecast issue time. © Digitransit via HSL, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [terms of use](https://www.digitransit.fi/en/developers/apis/7-terms-of-use/).
* [Stockholm](https://coolcode.ca/transitreceipt/forecasts/?city=stockholm) uses [Samtrafiken / Trafiklab GTFS Sweden 3](https://www.trafiklab.se/api/gtfs-datasets/gtfs-sweden/) under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). CoolCode matches explicit SL departure forecasts to the national timetable by trip, active service day and stop using the Uppsala rules below. The count before the 100-trip limit covers successful matches only.

\* TriMet and TransitTracker are registered trademarks of TriMet. All rights reserved.

### Checking the four sources

Set `TRIMET_APP_ID`, `DIGITRANSIT_SUBSCRIPTION_KEY`, `TRAFIKLAB_SWEDEN3_STATIC_KEY` and `TRAFIKLAB_SWEDEN3_RT_KEY` as repository Actions secrets. The hourly workflow checks Portland and Helsinki when at least 45 minutes have elapsed. Stockholm uses one national timetable and one SL TripUpdates download on the first eligible run at or after 12:00 UTC each day. An initial check can run earlier.

For a targeted check, run **Transit forecasts · Check selected sources** on main. Keep **due** to respect the intervals or choose one city to force a retry. Each forced Stockholm retry consumes another national timetable request. This workflow saves results for the next Pages build.

The [source checks](https://coolcode.ca/transitreceipt/api-health.json) distinguish missing or rejected credentials, quota limits, upstream failures and invalid responses. A successful check can find no eligible trips in a quiet hour. A failed timetable match can also leave both source checks successful, but triggers a workflow failure. When no replacement sample is available, the board labels the last saved comparison and explains the latest check.

## Uppsala departure forecasts

[Compare UL departures](https://coolcode.ca/transitreceipt/sweden/) in Uppsala County, Sweden. Select a route, search by stop or destination and inspect early and late forecasts. The bars count one explicit upcoming forecast per matched trip and service day. The local timetable and prediction appear together. Filters stay in the tab. No transit API receives a browser request.

[Samtrafiken / Trafiklab GTFS Regional](https://www.trafiklab.se/api/gtfs-datasets/gtfs-regional/) supplies the UL timetable and TripUpdates under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The separate [Gotland comparison](https://coolcode.ca/transitreceipt/networks/?source=gotland) uses a KoDa timetable archive. Neither sample measures completed service.

* Match the operator, trip, active date in calendar_dates.txt and stop sequence. If supplied, route, direction and stop ID must agree. A missing stop sequence requires a unique visit to the stop. Service hours after midnight use GTFS elapsed time from local noon minus twelve hours in Europe/Stockholm. Without a service date, just one candidate must fall within two hours of the feed timestamp.
* Use the earliest explicit departure prediction in the next hour, with the scheduled time within two hours of the feed timestamp. An absolute forecast takes precedence over a stop-level delay. Do not assume a missing update means zero delay. Skip cancelled trips, non-scheduled stops, known non-boarding calls, duplicate trip descriptors and old per-trip reports. Explicit cancellations are counted separately. The denominator includes updates that cannot be joined.
* Set Actions secrets `TRAFIKLAB_REGIONAL_STATIC_KEY` and `TRAFIKLAB_REGIONAL_RT_KEY` from the two **GTFS Regional** products, separately from KoDa and GTFS Sweden 3. The existing hourly workflow attempts the pair once each UTC day after 12:00 and on first publication. Bronze allows 65 monthly static requests. Each attempt uses one timetable ZIP and one TripUpdates request. For an intentional retry choose **Run workflow** and select **Recheck only the UL Regional timetable and trip forecasts**. Leave the other recheck box clear.
* After installing requirements, `python3 scripts/sweden.py` uses the same gate. Set `RECHECK_SWEDEN=true` to force one sample. The [public snapshot](https://coolcode.ca/transitreceipt/data/world/sweden.json) contains public route, stop and destination labels, times and aggregate counts. It omits trip and vehicle IDs. Missing keys, upstream problems and invalid data have separate [receipts](https://coolcode.ca/transitreceipt/api-health.json). A failed join can retain two valid source checks while flagging the sample. The last verified data remains visible with a warning, and the workflow reports the failure.

## German station lifts and escalators

[Check German stations](https://coolcode.ca/transitreceipt/facilities/) uses [DB InfraGO AG’s FaSta API](https://developers.deutschebahn.com/db-api-marketplace/apis/product/fasta) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We select public equipment IDs, location descriptions, status, explanatory text and any planned return dates. We translate the status labels and put reported outages and unknowns first. An operating lift does not establish step-free access for a whole journey. Confirm the route and any assistance with DB.

The visitor chooses a station and explicitly requests the report. Only its station number is sent to the CoolCode mobility Worker. Filters stay in memory. The Worker holds both credentials, checks returned station IDs, rejects empty or malformed inventories and caches successful reports for three minutes. The retrieval time uses Europe/Berlin. The screen warns after five minutes and on a failed refresh. Selecting another station clears the previous results.

Station numbers in `web/facilities/model.mjs` were matched to DB’s numbered [station plans](https://www.bahnhof.de/downloads/station-plans/1071.pdf) on December 19, 2026. They differ from journey planner EVA IDs. To add a station, verify its plan, add its number to the [Worker allowlist](https://github.com/jsdyer/jsdyer.github.io/blob/main/services/provider-apis/src/db.mjs) and test the deployed endpoint before adding the station to that map. The Worker needs `DB_CLIENT_ID` and `DB_CLIENT_SECRET` for the FaSta product. Monitor the paired check under [API keys](https://coolcode.ca/admin/#api-keys). No DB credentials belong in Transit Receipt.

## What if I miss this bus?

[Try route 3 at Mumford Terminal](https://coolcode.ca/transitreceipt/gaps/?day=20261210&trip=4702825). On December 10 the scheduled arrivals were 17:58 and 18:08. The first matched GPS readings were at 17:58:17 and 18:05:13 Atlantic time, 6 minutes 56 seconds apart. This example was chosen for having two sightings. It cannot establish when a passenger could board.

We checked every scheduled boarding call toward Burnside via Bridge Terminal at Bay 1 (7285), December 9–17, 2026. The denominator is 637 calls from Halifax Transit GTFS edition `2026_11_November_20261118`, including trips with no usable reading. Of those, 373 have an eligible estimate and 14 have a matched sighting. Only one of 628 adjacent same-day pairs qualifies. Missing evidence cannot establish a cancellation or delay.

The exact trip, date, stop, sequence, route, direction and timetable edition must agree. Each matched visit needs an estimate saved before the first eligible reading in the same collection run. The archive records its run via the associated alerts receipt ID. We exclude missing run IDs. We keep the first reported stop or slow GPS encounter within 60 metres (at most 1.5 m/s) aged 0–120 seconds. Sighting and capture order must agree. No comparisons bridge a service day, unmatched call, separate run or interval over 90 seconds between saved samples at the stop. Saved forecasts document poll cadence, without proving continuous GPS coverage. The example links directly to the original compressed receipts.

[Explore the separate TTC bus delay log](https://coolcode.ca/transitreceipt/gaps/?view=toronto&line=29+DUFFERIN&month=2025-01). Each row counts once, even if several reports refer to one incident. From January 2025 through October 2026, 112,771 entries cover 669 dates. `Min Delay` is the delay to the following bus's schedule. The file lacks a denominator for on-time percentages. Zero minutes, absent rows and missing code descriptions remain distinct. Each grouped row stores the published line index, incident code, row count, count over zero minutes and count of at least 15 minutes. We keep line variants separate and correct double-encoded dashes in the code descriptions.

Both pages are fixed editions reviewed December 18, 2026. Filters run locally. The address bar records selections, which travel with shared links and reloads. Neither page requests location. The grouped Toronto file omits vehicle numbers and incident locations.

### Reproducing the historical editions

Use the matching [Halifax GTFS ZIP](https://gtfs.halifax.ca/static/google_transit.zip) and the **TTC Bus Delay Data since 2025** and **Code Descriptions** CSVs from [Toronto Open Data](https://open.toronto.ca/dataset/ttc-bus-delay-data/). The providers replace current downloads. Verify the original SHA-256 hashes in the two JSON files before reproducing this edition. Review dates, coverage, code definitions, examples, source hashes and tests before importing any newer edition. With those files locally, run `python3 scripts/import_gaps.py halifax.zip ttc.csv codes.csv`, then the regular tests and offline build. No scheduled collector changes are required.

Contains information licensed under the [Open Government Licence — Halifax](https://data-hrm.hub.arcgis.com/pages/open-data-licence). Contains information licensed under the [Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/).

## Halifax bus network

[Look up Route 1 at Barrington and Duke](https://coolcode.ca/transitreceipt/?agency=halifax&line=1&stop=6107#bus-guide), search for a street or choose a different boarding stop. Open an **Estimate** or **Nearby GPS** example to see a saved reading, the schedule, the service date and the stop sequence. The December 18 timetable included 79 bus routes and 2,356 boarding stops. The number of stops with evidence changes each hour. The timetable date changes the planned trips only.

The existing collector passes its [Halifax Transit](https://www.halifax.ca/transportation/halifax-transit/transit-technology/general-transit-feed-gtfs) trip updates and vehicle positions into `scripts/halifax.py` during each polling window. The network board keeps the first eligible arrival estimate more than 30 seconds and up to 30 minutes ahead for each dated stop visit. GPS is a separate measured position. The first call on a trip is compared to scheduled departure for GPS, since a bus can wait at its starting bay. Other GPS comparisons use scheduled arrival. An estimate uses scheduled arrival even at the first stop. Each comparison also requires the scheduled route, active service day, stop ID, stop order, direction when supplied and a regular pickup before the last stop. We reject duplicate conflicts and omit frequency-based and nonstandard trips.

The collector rebuilds the timetable on a new Halifax date or GTFS edition. It keeps the latest validated network sample in `web/data/world/halifax.json`. Running the usual build and tests below validates this file and splits it into the search index and one file per route under `data/world/halifax/`. An invalid sample leaves the previous dated board intact. Search terms stay in the browser. CoolCode receives requests for the selected route file. The seven-stop archive and Halifax Next return-link index keep their previous scope. Searches across the larger network do not generate extra provider requests or one permanent receipt per stop and poll.

### Reading GPS coverage

Open the **GPS** trip counts in Halifax, Vancouver or Laval. An eligible trip has at least one position no more than two minutes old matched to a scheduled boarding call within two hours of the reading. A matched trip also has at least one such reading within 30 metres of the reported stop. Each trip counts once per service day in the latest sample across all routes. A sample with no matches is different from an older edition with no eligibility count. The Vancouver panel also has a separate seven-day history of individual stop visits. Winnipeg and Edmonton provide historical summaries here, so they have no GPS denominator.

For example, at 00:29 Halifax time on December 18, 2026 the collector saw some positions labelled with the 18th service day for trips timed after 24:00. That combination put the scheduled stop on the 19th. Those positions were excluded. We never change a reported service day to force a match. A missing observation does not tell us whether a trip ran. The window length and coverage vary by provider, so these counts cannot rank bus reliability.

## Laval

[Search STL buses](https://coolcode.ca/transitreceipt/?agency=laval) or open [route 151 at Terminus Côte-Vertu, stop 40151](https://coolcode.ca/transitreceipt/?agency=laval&line=151&stop=laval%3ACP40151&dir=N#bus-guide). Try a route, stop code or street name. Select the destination and stop, then choose the date and local time. The day’s timetable and missed-bus calculation use scheduled departures only. Open an estimate, GPS or alert example for a stop with a recent match. The sample has its own date and stays fixed when you change the timetable date.

* The [Société de transport de Laval](https://stlaval.ca/affaires/donnees-ouvertes) retains rights to the data. This independent service uses the [STL GTFS timetable](https://www.stlaval.ca/datas/opendata/GTF_STL.zip) and approved GTFS Realtime feeds for trip updates, vehicle positions and service alerts. STL provides these data as is and can change or withdraw them. Check [STL schedules](https://stlaval.ca/horaire/bus) before travelling. Searches stay in the tab. CoolCode serves the stop index and the selected route file.
* The existing hourly collector takes one snapshot of each feed. Run `python3 scripts/laval.py` after installing the existing requirements to refresh only Laval. The offline build validates `web/data/world/laval.json` and splits it by route. The complete snapshot replaces the previous one only after validation. `data/laval-status.json` records its successful UTC check. The daily schedule also refreshes when the edition changes. It spans up to seven prior and fourteen following days, limited to the published calendar.
* Calendar exceptions take priority over weekday rules. Times after 24:00 appear on their local calendar date, using GTFS elapsed time from noon minus twelve hours. We exclude final stops and nonregular pickups. Seasonal prefixes may differ between a holiday trip and its route. We require a single matching active service for the reported date, exact route and trip suffixes, stop ID including any CP marker, and numeric stop sequence. The source details identify the trip, service date and sequence for each matched event.
* The latest sample includes explicit arrival or departure estimates for the next 30 minutes. A separate GPS reading must be at most two minutes old and within 30 metres of the named stop. We exclude readings over two hours from the timetable. GPS comparisons use the scheduled arrival, or departure at the first stop. We discard coordinates and vehicle identifiers. Neither a forecast nor a nearby reading proves service, cancellation or punctuality.
* Alerts use the agency’s published selectors and active periods at capture. A notice covering several stops may describe a detour elsewhere along the route. A missing match leaves service uncertain. For current service, consult the agency directly.

## Links between transit tools

The build derives `data/halifax-links.json` from the validated Halifax timetable. Each entry identifies the last scheduled pickup for a stop, route and local calendar day. It omits ties between different destinations. Halifax Next checks the feed digest and exact pickup before offering a link. Refresh the timetable as usual and rebuild when changing coverage. No separate collector is needed.

## Comparing the schedule with bus GPS in Vancouver

Choose a route and stop on the [Vancouver board](https://coolcode.ca/transitreceipt/?agency=translink). GPS times cover recent samples at that stop in the selected direction, across destinations. Choose a different stop with readings or open GPS coverage to explore other routes. Each time uses the vehicle report’s timestamp in Vancouver local time. Changing the timetable date only changes the planned departures.

On December 15, 2026, a [four-snapshot check](https://github.com/jsdyer/transitreceipt/actions/runs/49556497743) found 4,000 TransLink bus positions. All indicated travel towards a stop. None supplied speed or an explicit stopped signal. The older test required one of those two signals. The collector now uses the existing [position feed](https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/gtfs/gtfs-realtime) and the [GTFS timetable](https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/gtfs/gtfs-data) across all TransLink bus routes.

* Match the trip, active service day, route, direction when supplied, stop ID and stop sequence. The measured position must be at most 120 seconds old and within 30 metres of the reported stop. Reject conflicting measurements, ambiguous sequences, nonregular pickups, final stops and clock differences over two hours.
* At intermediate stops the comparison uses the scheduled arrival. At the start of a trip it uses the scheduled departure. TransLink’s approximate times are flagged. A bus can pass by or wait nearby. No arrival, departure, missed trip or punctuality rate is inferred.
* Save the first qualifying reading per dated trip and stop sequence. Keep up to seven local calendar days, capped at 500,000 visits, in `web/data/world/bus-positions.json`. A hash deduplicates visits across runs. The build strips this key and splits the data by route. Coordinates, vehicle identifiers and raw feeds are never saved. The GPS panel uses the most recent successful batch and shows its date under coverage. A missing sample cannot establish a cancellation.
* Sampling uses the existing ten checks roughly a minute apart each hour. Older per-bay Carvolth estimates remain accessible via saved links. Forecast comparisons remain available under Estimate changes. Halifax retains the separate, stricter sighting rule and archive.

## Route reports, scheduled pickups and passenger counts

The [99 B-Line](https://coolcode.ca/transitreceipt/?agency=translink&line=99) shows 81.9% for 2025. This is the rounded 81.86137226% in the [TransLink annual CSV](https://www.translink.ca/-/media/translink/documents/plans-and-projects/managing-the-transit-network/tspr/csv-data/2025/tspr2025_bus_yearline.csv) for line 99. Changing the stop, direction or time leaves that whole-route figure unchanged. The dated checks show how often arrival forecasts moved across the route. They cannot establish when a bus departed. The timetable lists scheduled pickups. The next-bus link sends the selected public stop number to TransLink when opened.

In a Vancouver route’s **Compare routes and see sources** panel, follow the [HandyDART archive link](https://www.translink.ca/-/media/translink/documents/about-translink/freedom-of-information/handydart-trips-taxis-and-undelivered-trips.pdf) for the agency’s separate door-to-door service records. This links to the two-page scan at TransLink. Its figures are excluded from the bus comparisons and downloads.

The timetable covers regular bus pickups across Metro Vancouver, Halifax and Laval. For example, try [the 99 B-Line](https://coolcode.ca/transitreceipt/?agency=translink&line=99), [Carvolth Bay 9](https://coolcode.ca/transitreceipt/?agency=translink&line=555&stop=61717) or [the N19 from Surrey Central](https://coolcode.ca/transitreceipt/?agency=translink&line=N19&stop=55210). Choose a route, stop, destination, date and local time. Each button starts a new search from that departure. If service ends for the day, the next option includes its date. A transfer example uses two scheduled departures and editable assumptions about the incoming bus and walk. The timetable link includes the public selections. The browser handles the calculations locally. A saved trip can link to the next pickup when the timetable still covers its date and matches its route, stop and time.

The Vancouver tab covers the TransLink bus network and starts at Commercial–Broadway Station. The finder searches local route titles and stop names or numbers. Only the selected route file is requested. A timetable link includes its route, boarding stop, destination, direction, date and time. Coverage is regular bus pickups in the current schedule. The December 2026 edition has 232 routes and 8,556 boarding stops. Rail, SeaBus, final drop-offs, non-public pickups and conflicting route signs are excluded. The available pickup count changes with the timetable.

The scheduled job uses the existing [static TransLink download](https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/gtfs/gtfs-data). The network_bus setting enables a new network snapshot whenever the timetable edition or local day changes. The collector packs service calendars and departures into `web/data/world/translink-network.json`. The offline build verifies that it matches the stop snapshot, then serves a search index and one small file per route under `data/world/translink/`. There is no extra request to TransLink per route. Approximate departures use the low bit of twice the GTFS service seconds. Dated service calendars resolve trips after midnight. Run the existing build, tests and publication steps below. The earlier schedule check in `data/schedule-status.json` covers both timetables.

Route and arrival data used in this product or service is provided by permission of TransLink. TransLink assumes no responsibility for the accuracy or currency of the Data used in this product or service.

The existing collector reuses the agency GTFS downloads to refresh the rolling timetable in `web/data/world/stop-schedule.json` daily. The builder in `scripts/stop_schedule.py` applies calendar exceptions, overnight service and pickup restrictions. A failed refresh keeps the previous validated schedule. The earlier of the two successful checks appears in `data/schedule-status.json` under `oldest`. The offline build also generates `data/forecast-changes.json` from saved forecasts. For trips with multiple updates at the same stop, it compares the first and last estimates and counts shifts of at least two minutes. This measures how much the forecast changed. It cannot measure punctuality.

Across TransLink bus routes, `scripts/network_samples.py` uses the existing keyed trip updates to save up to 14 local days of counts by bus route in `web/data/world/network-samples.json`. The first successful multi-sample run starts the series. The collector compares the first and last fresh forecast for the same trip, service date, start time, stop and sequence within each run. Estimates must be more than 30 seconds and at most 30 minutes ahead. One bus can appear at several stops or in multiple windows. The summary has no vehicle or trip IDs. The older Carvolth forecast snapshots are preserved. New stop-level prediction receipts continue for Halifax. Older network forecasts cannot be backfilled.

The agency reports are dated snapshots. To update `web/data/agency-records.json`, download the annual bus indicators from the [TransLink service performance review](https://www.translink.ca/tspr). Read `On_Time_Performance_Percentage` by `Lineno_renamed` and `CalendarYear`, rounded to one decimal place. Preserve combined route numbers and omit routes missing the final year. Keep regional results separate. For Halifax see [pages 25–30 of the August 2025 report](https://cdn.halifax.ca/sites/default/files/documents/city-hall/standing-committees/250821tsc1312.pdf#page=25). Record the reporting period, weekday, peak and express figures and leave blanks null. A new citywide percentage or a qualitative change does not replace an older route percentage.

For `web/data/crowding.json`, use the [TransLink peak passenger load CSV](https://www.translink.ca/-/media/translink/documents/plans-and-projects/managing-the-transit-network/tspr/csv-data/2025/tspr2025_bus_peakload_yearlinedaytypeseasontimerangedirection.csv) for all published bus routes. Select the report year and group by route, direction, day type, season and time band. Keep non-null `Average_Peak_Passenger_Load` values. This is an average count at the busiest point of a trip. It cannot tell riders how many seats are free now. The 2025 reports match 205 current routes for on-time rates and 214 for passenger averages. Where the agency combines two lines, the result names both. Missing results stay blank. Update the linked sources and tests with each edition, then run `python3 scripts/import_translink_reports.py ANNUAL.csv LOADS.csv --checked YYYY-MM-DD`. These reports require no new API key.

Contains information licensed under the [Open Government Licence - TransLink](https://www.translink.ca/-/media/translink/documents/plans-and-projects/managing-the-transit-network/tspr/open-government-license-translink-tspr.pdf).

## [How close were vehicle reports to the estimates?](https://coolcode.ca/transitreceipt/?agency=halifax&entity=halifax%3A6107&day=2026-12-04&bin=0#errors)

The paired chart uses the whole local stop-day, independent of the saved time and the separate schedule tolerance. Pick a lead time, then narrow by stop sequence and scheduled half hour. Changing the lead or sequence resets the half hour. The chart link preserves the day, filters, reference and selected bar. Filters run locally on the existing stop-day JSON. Following or sharing the link includes those public settings in its URL. Only Halifax and Langley have these receipts. The Winnipeg and Edmonton monthly figures cannot supply this distribution.

Use the first retained sighting for each agency, trip, service date, start time, stop and sequence. Lead equals predicted time minus capture time. Keep only forecasts saved before the sighting, including each lower lead limit and excluding each upper one except 30 minutes. Choose the latest eligible capture per visit, breaking ties by the largest receipt ID. Require a timetable on the chosen prediction and a single consistent scheduled time across the visit. The selection notes separate missing later sightings, visits outside the lead range and missing or conflicting schedules. A capture spanning midnight belongs to its local save date. Sequence 1 suggests a possible trip start. Other sequence numbering can hide starts, and a bus can wait at a terminal before passengers board.

Subtract prediction or schedule from the same sighting in seconds. Negative means earlier. Zero requires equality to the second. Each side groups gaps under one minute, one to under three minutes and at least three minutes. The chart reports minutes and linearly interpolates quartiles at fractions of the distance between the first and last sorted ranks. Compare absolute gaps before rounding and count equal gaps separately. The archive is a sparse sample, insufficient to score a route.

In the [December 4 stop-day data](https://coolcode.ca/transitreceipt/data/days/halifax-6107-2026-12-04.json), 12 of 278 visits had later sightings. In the default lead range, 30 eligible forecasts reduce to 10 paired visits. The median sighting was 65.5 seconds earlier than predicted. The prediction was closer five times, the schedule four times and one pair tied. For a late example, [open the rightmost bar at Water Street Terminal](https://coolcode.ca/transitreceipt/?agency=halifax&entity=halifax%3A8435&day=2026-12-05&lead=0&bin=6#errors). The sighting for trip 4691834 was 3 minutes 21 seconds after the prediction. Choose the trip to inspect its times, timetable version, source receipts and connection calculator.

Lead ranges and computation live in `web/errors-model.mjs`. After changes run the existing tests and offline build below, then install `tests/browser-requirements.txt` and Chromium and run `python3 tests/browser_smoke.py`. Publish on main. There is no extra collection or credential step.

## [Compare cities](https://coolcode.ca/transitreceipt/?view=compare)

Winnipeg counts departures from one minute early through five minutes late as on time. Edmonton supplies a percentage directly. Choose a shared calendar month and a second reference month. The two cards show percentage-point changes within each city. The full Edmonton history also shows months without Winnipeg observations. A blank bar is missing information.

The [City of Edmonton bus on-time series](https://data.edmonton.ca/d/sfwk-p9kr) publishes monthly fractions for bus trips at timing points. The [keyless JSON resource](https://data.edmonton.ca/resource/sfwk-p9kr.json) supplies the reporting period and proportion. Convert the proportion to a percentage. The [dataset notes](https://data.edmonton.ca/api/views/sfwk-p9kr.json) say one minute early, but the field description says zero minutes early. We do not assume the two cities have identical rules. The source supplies neither a trip count nor separate early and late counts. Contains information licensed under the [Open Government Licence – Edmonton](https://data.edmonton.ca/stories/s/Open-Government-Licence-Edmonton/msh8-if28/).

The [Winnipeg Transit archive](https://data.winnipeg.ca/d/cymk-nyei) has a [keyless file directory](https://data.winnipeg.ca/resource/cymk-nyei.json). Monthly ZIPs contain GPS departure logs. A positive deviation means early. Above 60 seconds counts as early, below −300 counts as late and both boundary seconds are inside the window. Count each usable stop departure once. Weight the system share by the number of departures. A bus can contribute many stops. Rows missing usable deviations or outside the local month are excluded. GPS and transmission errors may remain. Contains information licensed under the [Open Government Licence – Winnipeg](https://data.winnipeg.ca/open-data-licence).

For the Winnipeg breakdown, route numbers and the first recorded route name in each monthly file identify the service. Saturday and Sunday are weekend days. The local scheduled time determines the band beginning at 00:00, 06:00, 10:00, 15:00 or 19:00. Comparing stop-level records with a timing-point series cannot establish a system ranking. No arrival predictions, Halifax or Langley sightings, or missed-connection assumptions enter either percentage.

The existing hourly collection calls scripts/performance.py through scripts/world.py. Each due check refreshes Edmonton and adds the latest missing common Winnipeg month. The job checks daily during historical backfill and weekly once caught up. It downloads at most one Winnipeg month per check. The archive is validated against source row counts, day totals and route totals before publishing. A failed check leaves the previous edition in place. The independent data/world/performance.json has a UTC checked timestamp. Only monthly aggregates and route labels are committed. No new credentials are needed. The visitor loads that file on opening the tab and all filtering stays local. Shared URLs contain the month, reference month, chart range and optional route, day group, metric and time slot.

## [Missed connection](https://coolcode.ca/transitreceipt/?view=connection)

Compare the scheduled transfer with your actual journey. Enter local arrival and departure times and one walk or boarding allowance in whole minutes. If you missed the first bus, use the departure you eventually caught for the final time. The calculation treats being ready at the departure second as catching that bus. Try moving the arrival one minute either way or jumping to the last arrival that would make the connection.

The scheduled wait runs from scheduled arrival plus walk until planned departure. Actual waiting runs from actual arrival plus walk to the departure caught. Extra waiting equals actual wait minus scheduled wait. Departure delay instead compares the actual departure caught with the scheduled one. The difference between these measures is the incoming arrival delay. A negative difference means less waiting or an earlier departure. A plan with no viable transfer or two missed departures requires corrected input.

Choose a saved stop trip with a timetable and a later sighting, then use the button next to that trip to import its arrival times. The sighting is a proxy. The walk, first departure and later departure are editable assumptions. The archive cannot tell us if anyone boarded. Calculations stay in the tab. Time differences use one local clock, each interval under 12 hours, including trips across midnight. Avoid clock changes. No new provider, schedule or credential is needed.

Edit the examples in web/connection-model.mjs or the default walk, buffer and service interval on fromReceipt. Run the test commands below and publish on main.

## Saved trips at Carvolth Exchange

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

Halifax is enabled immediately without a key. The separate long-term archive uses the selected stop IDs listed in `config.json` for Barrington/Duke, Spring Garden/South Park, Water Street Terminal, and one bay at each of Mumford and Bridge terminals. The network board covers additional stops. Changing this list changes the permanent archive from that point forward.

The published archive includes Langley. To enable TransLink in another deployment, add the repository Actions secret **TRANSLINK_API_KEY** using your TransLink developer key, then run the workflow. The collector resolves bus trips and stops across Metro Vancouver from TransLink’s current static GTFS. It never writes the key into receipts, the site, or logs. Do not paste a key into public configuration.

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

The Winnipeg dashboard starts with monthly performance and route data. Edmonton opens with just the monthly percentages and corresponding Winnipeg reporting days. The dashboard and city comparison share a single download. A direct link to another tool such as the connection calculator leaves that data unloaded. Historical stop searches load the browse list and selected day on demand. The timetable and stop archive scripts load only on the screens that need them.

Download the archive index, one UTC month of that index or the latest 14 days of forecast and observation data from the method section. Extracting `data/archive.json.gz` or `data/index.json.gz` gives the corresponding plain JSON file byte for byte. Existing links and individual receipts stay available. Each build records sizes in `data/sizes.json` and warns on growth beyond the budgets in `scripts/delivery.py`. Browser checks keep the bulk downloads out of the first visit.

Older receipts remain downloadable through `data/archive.json` and retained in Git history. The archive is the durable record; Actions artifact retention is unrelated. Observation revisions remain in their dated source receipts; the dashboard uses the latest reading (or earliest stop encounter for transit). CSV export covers the selected receipt and filter. JSON and individual compressed receipt downloads preserve source links.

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

GitHub Actions schedules refreshes through [pages.yml](.github/workflows/pages.yml). GitHub can disable public schedules after 60 days of inactivity. The weekly [schedule guard](.github/workflows/schedule-guard.yml) asks GitHub to keep the listed workflows and the guard itself enabled. It can restore workflows disabled for inactivity, respects manual disables and never collects data.

The [CoolCode VPS watchdog](https://github.com/jsdyer/jsdyer.github.io/tree/main/services/refresh-watchdog) checks the central registry every five minutes. With GitHub App access, it can request an overdue run through GitHub Actions after a grace period. A dispatch alone does not confirm publication. Compare the [run history](https://github.com/jsdyer/transitreceipt/actions) with the published timestamps in the [target list](https://github.com/jsdyer/jsdyer.github.io/blob/main/services/refresh-watchdog/targets.json).
<!-- /schedule-reliability -->

TransLink public route numbers come from routes.txt at collection time. The versioned fallback in config.json covers five IDs in earlier receipts during that schedule’s service dates. The original route ID stays visible. Collection status includes aggregate counts of vehicle reports, reports naming sampled stops, and qualifying encounters. These count samples and may include repeated vehicles.

## Timetables and early or late comparisons

The saved time is when the collector captured an estimate. Both the prediction and timetable use the arrival field. A GPS encounter means the vehicle reported a speed of at most 1.5 m/s within 60 m of the stop. The other accepted signal is an explicit STOPPED_AT report. Neither provides a departure time.

For example, on December 6, 2026 at Halifax Bridge Terminal Bay 1 the 09:20:14 receipt predicted Route 55 at 09:27:52 against a 09:27:00 timetable. Bus 3316 qualified as a GPS encounter at 09:20:48. That places the sighting 6 min 12 sec before schedule and the prediction 52 sec after it. Route 62 on that receipt had no matching sighting.

The optional archive chart subtracts the scheduled arrival from each time when a later vehicle report is available. The expanded prediction history compares the sighting with each saved estimate. Without a later report the chart is omitted, and the exact times remain available in the details. Zero means equality to the second. No agency punctuality threshold is assumed.

Static GTFS joins require a matching route, trip, service date (including exceptions), stop and sequence. Frequency trips, explicit trip start times and ambiguous stop times are skipped. GTFS clocks can exceed 24 hours and are measured from service-day local noon minus twelve hours. Approximate timepoints are labelled. New receipts retain the schedule version and ZIP checksum where matched. The dated retrospective references under timetables/ use the December 4, 2026 official feeds for older receipts through the capture cutoff in each file. These may reflect revisions and older records lack some service flags. Reproduce a reference with python scripts/timetable.py AGENCY ORIGINAL_ZIP YYYY-MM-DD against the corresponding archive revision. Preserve the historical files when feeds change.

The stop directory at stops/ lists local capture dates. Each trip-stop visit counts once per date. Conflicting timetable times and missing comparisons are excluded from the median and the early, exact and late counts. A visit captured on two dates can appear on both. The full archive and the older 14-day download remain available.

### Testing a changed Regional key

For a short, explicit verification without running the bus archive, select **Uppsala · Check Regional sources** on main. It checks one pair, runs the parser tests and saves the validated public snapshot or failure status for the next full Pages publication. The same two calls count toward the monthly limits. Check the new timestamp before dispatching again. The collector advertises gzip support as [required by Trafiklab](https://support.trafiklab.se/org/trafiklabse/d/gtfs-and-gtfs-rt-data/). An HTTP 406 indicates a rejected representation.

### Checking four more network feeds

[Compare trip reports and service weeks](https://coolcode.ca/transitreceipt/networks/). The GO and Ottawa views compare distinct trip IDs in vehicle positions and stop updates, without claiming a particular stop, date or arrival. We reject feeds older than 20 minutes, more than five minutes ahead, or issued more than ten minutes apart. The historical tabs count active trip entries for seven days starting on the second Monday of each sampled month. Gotland uses the last complete month. The Bay Area compares two monthly editions among the last three completed months, with their dates printed above the table. A missing monthly release may be skipped only after a 404. A quota or access error stops the attempt. The large regional 511 zip files stream to temporary disk one at a time. We read only the calendar, exceptions and trips, then close and delete the temporary archive. Calendar exceptions apply. Frequency entries count once and a scheduled trip does not establish that the trip ran.

The hourly Pages workflow checks Ontario feed coverage and revalidates the two historical timetable editions daily in UTC. Checks also run on trusted main updates. To recheck credentials immediately, run **Receipts → Run workflow** on main with **recheck_networks** selected. This skips the normal ten-minute bus sampling window for that run. Keep these four **repository Actions secrets** separate.

| Secret | Official source | Scope |
| --- | --- | --- |
| `METROLINX_API_KEY` | [GO Transit API](https://api.openmetrolinx.com/OpenDataAPI/Help) | GO trip updates and vehicle positions |
| `OC_TRANSPO_API_KEY` | [OC Transpo GTFS-RT](https://nextrip-public-api.developer.azure-api.net/) | Ottawa trip updates and vehicle positions, one active subscription key |
| `SF511_API_KEY` | [511 SF Bay](https://511.org/open-data/transit) | Historical regional schedules, operator RG |
| `TRAFIKLAB_KODA_KEY` | [Trafiklab KoDa](https://www.trafiklab.se/api/our-apis/koda/) | Gotland's historical regional timetable |

`python3 scripts/networks.py` updates a strictly validated aggregate in `web/data/world/networks.json`. Never paste credentials into commands, URLs, files or reports. No keyed request URLs, feed text, vehicle IDs or locations enter the published data. A missing credential, denied access, quota, outage or malformed response raises an Actions error annotation and keeps that provider's previous good data. A file larger than the local size limit is invalid, while timeouts are upstream failures. The other sources can still publish. During a run, the one-day verified-network-counts artifact has the validated public aggregate before the longer bus sampling and browser tests finish. The build generates a separate [admin health summary](https://coolcode.ca/transitreceipt/api-health.json) with only key names, states and attempt/success timestamps. HTTP 401 and 403 indicate access refusal, including subscription and gateway restrictions. A successful Pages job alone does not establish upstream health.

Contains information licensed under the [Open Government Licence - Ontario - Metrolinx](https://assets.metrolinx.com/image/upload/v1663237565/Documents/Metrolinx/Open-Government-Licence-Ontario-Metrolinx.pdf). Other credits include [OC Transpo](https://www.octranspo.com/en/plan-your-trip/travel-tools/developers/dev-terms/) and [Trafiklab KoDa, CC0](https://www.trafiklab.se/api/our-apis/koda/license/). Data provided by [511.org](https://www.511.org/). An independent historical comparison, with no endorsement implied.
