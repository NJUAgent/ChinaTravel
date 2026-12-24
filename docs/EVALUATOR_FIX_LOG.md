# Evaluator and planner repair log

Reference code [f445e00](https://github.com/NJUAgent/ChinaTravel/commit/f445e00). Reference sandbox [885c7dad14](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel-Sandbox/tree/885c7dad143bf040238ddca263f4788d582ee0f4).

| Area | Cause | Effect | Implementation |
| --- | --- | --- | --- |
| Overnight hours | [187f0cb](https://github.com/NJUAgent/ChinaTravel/commit/187f0cb) moved closing past 24:00 while leaving early arrivals on the original day. Planner filters also compared raw clock times. | A 01:00 visit to a venue open 17:00–02:00 failed. Sorting could assign a negative operating duration. | Use 00:00–02:00 and 17:00–24:00 as separate intervals on each date. Calculate duration modulo one day, treating equal endpoints as all day. Require a positive visit within one interval. Ending at closing is valid. |
| Breakfast | The hotel branch checked 06:00–09:00. Ordinary restaurants checked only lunch and dinner. This distinction was present in [6390402](https://github.com/NJUAgent/ChinaTravel/commit/6390402). | An open restaurant could serve a scheduled breakfast at 18:00 without a meal-time violation. | Both branches require positive overlap with 06:00–09:00. Restaurants must also be open throughout the meal. Planners wait for service to begin and reject starts at or after the cutoff. |
| Clock fields | Both schemas checked only the number of digits. | Invalid times such as 08:75 reached arithmetic that treated them as another clock time. | Validate activity and transport times from 00:00 to 23:59 plus 24:00. Overnight trains and flights still use clock times on the next day. |
| Attraction prices | Planners and comparison logic converted unit prices to integers. | The sandbox contains 143 fractional attraction prices per language. A three-person visit to Chongqing Zoo could be priced at 72 instead of 73.50. | Preserve the numeric ticket price when planning and compare it directly to the sandbox price. The existing tolerance for multiplied costs is separate. |
| Transport counters | Cost and duration writes used different column labels from the three declared checks. | A single invalid metro cost added a fourth transport column, changing the overall denominator from 27 to 28. Later three-value assignments could fail. | Write to the declared cost and combined price, distance and duration columns. A single incorrect cost now gives 26/27 on an otherwise valid plan. |
| Transport lookup | Missing fields and failed or short routes could reach indexed access. | One malformed transfer could interrupt validation of subsequent activities. | Check leg fields and route length before indexing. Report unavailable routes with the existing three transport flags and continue. |
| Language selection | The symbolic summary function duplicated the evaluator without its per-query language setup. POI lookup indexed the city before checking its presence. | A previous call could determine the language of a later evaluation. An unknown city raised an exception. | Use the common evaluator and retain the three-value symbolic API. Resolve supported city names and return a diagnostic for an unknown city. |
| Examples | The files encoded a zero-distance transfer at the same station, truncated zoo prices and seven alternate English metro station names. | These examples provided inconsistent guidance to the planner. | Use an empty transfer list at the same station, charge 24.50 per ticket and 73.50 for three, and use station names returned by the route tool. |

## Verification

Run `python -m unittest discover -s tests` from the repository root after installing both sandboxes. The evaluator branch passed 72 tests. See `test_opening_hours.py`, `test_clock_schema.py` and `test_venue_and_transport_costs.py`.

The 12 repository examples provide a small diagnostic sample. The middle row holds the input plans fixed and uses the proposed English place data. The last row also updates the example files. These are separate comparisons.

| Code, data and examples | Chinese macro | Chinese micro | English macro | English micro |
| --- | ---: | ---: | ---: | ---: |
| Reference versions | 5/6 | 99.3827% | 1/6 | 95.6790% |
| Updated code and data, original examples | 2/6 | 97.5309% | 1/6 | 95.0617% |
| Updated code, data and examples | 6/6 | 100% | 6/6 | 100% |

The price check accounts for the three Chinese pass changes in day4 through day6. The English examples also contain station name differences. English day5 and day6 additionally depend on the proposed POI data in [sandbox PR 2](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel-Sandbox/discussions/2). These tests do not estimate a leaderboard change.

## Accommodation and metro retrieval

### Duplicate hotel listings

**Cause.** In both languages, the Shenzhen table has 498 rows for 402 distinct listings. Five hotels have 20 IDs each and one has two. All fields except the ID match within each group. Selection and proximity queries counted each row as a separate result.

**Effect.** Around Dalden Meijin Hotel, the first five results could all be the same hotel. Duplicate rows also occupied slots across pages.

**Implementation.** Apply the selection predicate to all original rows, then keep the first matching row per group of identical non-ID fields. An exact ID query returns the requested ID. Proximity queries remove duplicates before distance calculation, stable sorting and the result limit. A different price, room configuration, coordinate or other field keeps a listing distinct. Both paginated and structured tools use these methods. The source tables and IDs are unchanged.

**Verification.** In each language, all 3,866 original IDs across ten cities were retrieved individually. Shenzhen returns 40 full pages of ten and a final page of two. All six affected hotels returned five distinct listings when used as the center of an unrestricted five-result query. At Dalden Meijin Hotel the five IDs were 0, 325, 476, 96 and 88. The remaining nine cities had no such duplicate accommodation rows.

### Metro branches

**Cause.** Several branches share a line name. Assigning each stop list to a single dictionary key retained only the last branch. Shared track segments and a consecutive repetition of Fengxi River also produced repeated neighbors or a self-loop.

**Effect.** The route graph omitted 41 distinct station names and 45 undirected connections per language. Verbose route paths could be incomplete even though the nearest-station index contained those stops.

**Implementation.** Retain each branch under a unique internal key and map stations to valid branch keys. Build edges within each branch, keeping every distinct adjacency once in each direction. Nearest-station search collapses only identical name and coordinate pairs. Distinct coordinates with a common display name remain separate search candidates. The path display still uses station names as graph nodes. Fares and durations use the existing coordinate calculations.

| City | Station names restored | Undirected connections restored |
| --- | ---: | ---: |
| Shanghai | 10 | 10 |
| Hangzhou | 29 | 33 |
| Chengdu | 2 | 2 |

**Verification.** Every source adjacency between different station names is present in both directions. The comparison with commit `2434860` preserved every existing non-loop edge. Results matched for 100 nearest-station lookups and 100 metro travel queries per language across ten cities. All 12 example evaluation tables were unchanged by the retrieval update.

### Scan and tests

The bilingual scan covered 3,413 attractions, 4,655 restaurants, 3,866 accommodations, 5,345 train records, 720 flight records, 12,172 POI entries and 3,635 metro stop entries per language. No exact duplicate listings apart from ID were found in the attraction, restaurant, train or flight tables. Repeated POI entries with identical names and coordinates already resolve to one dictionary entry.

Run `python -m unittest discover -s tests -p 'test_hotel_and_metro_retrieval.py' -v` for the five targeted tests. The combined run with the preference branch and paired sandbox passed 86 tests.
