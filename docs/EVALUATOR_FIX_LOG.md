# Evaluator and planner repair log

Reference code [f445e00](https://github.com/NJUAgent/ChinaTravel/commit/f445e00). Reference sandbox [885c7dad14](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel-Sandbox/tree/885c7dad143bf040238ddca263f4788d582ee0f4).

| Area | Cause | Effect | Implementation |
| --- | --- | --- | --- |
| Overnight hours | [187f0cb](https://github.com/NJUAgent/ChinaTravel/commit/187f0cb) moved closing past 24:00 while leaving early arrivals on the original day. Planner filters also compared raw clock times. | A 01:00 visit to a venue open 17:00–02:00 failed. Sorting could assign a negative operating duration. | Use 00:00–02:00 and 17:00–24:00 as separate intervals on each date. Calculate duration modulo one day, treating equal endpoints as all day. Require a positive visit within one interval. Ending at closing is valid. |
| Breakfast | The hotel branch checked 06:00–09:00. Ordinary restaurants checked only lunch and dinner. This distinction was present in [6390402](https://github.com/NJUAgent/ChinaTravel/commit/6390402). | An open restaurant could serve a scheduled breakfast at 18:00 without a meal-time violation. | Both branches require positive overlap with 06:00–09:00. Restaurants must also be open throughout the meal. Planners wait for service to begin and reject starts at or after the cutoff. |
| Clock fields | Both schemas checked only the number of digits. | Invalid times such as 08:75 reached arithmetic that treated them as another clock time. | Validate activity and transport times from 00:00 to 23:59 plus 24:00. Overnight trains and flights still use clock times on the next day. |
| Missing numeric values | Python's JSON reader accepts `NaN` and `Infinity`, and the schema validator treated them as numbers. Comparisons with `NaN` are always false, so the cost check did not flag it. | A plan with `NaN` in a required price or cost passed the schema check. A hotel, meal or intercity activity with a correct price and a `NaN` cost could pass every check. | The schema check accepts only finite numbers. `null`, `NaN` and infinite values all fail. Schema and all-pass rates can decrease for archived results that contain them. |
| Room counts | The accommodation check multiplied the price by the plan's own room count without checking that count. | A plan could book zero rooms and pay nothing, or put any number of people in one room. | Require at least one room. When the query does not fix the room count, require one room for every two people, for either room type. A count fixed by the query is left to its hard constraint. A count that is only one alternative of an either-or rule does not fix it. Whole numbers written as floats, such as 2.0, are accepted. LLM-modulo feedback reports the same rule. |
| Plan header | Itinerary days were read by position, and transport was checked against the query's cities. The plan's own `day`, `start_city` and `target_city` were not compared with anything. | A plan could number every day 1 or name another city and still pass. | Require days numbered from 1 in order and cities equal to the query's, in either language. Failures count under the existing activity grounding column, so the micro denominator is unchanged. LLM-modulo feedback reports the same errors. |
| Attraction prices | Planners and comparison logic converted unit prices to integers. | The sandbox contains 143 fractional attraction prices per language. A three-person visit to Chongqing Zoo could be priced at 72 instead of 73.50. | Preserve the numeric ticket price when planning and compare it to the sandbox price with an absolute tolerance of 0.000001 yuan and zero relative tolerance. The existing tolerance for multiplied costs is separate. |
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


## Bilingual feedback and ticket validation

| Area | Cause | Effect | Implementation |
| --- | --- | --- | --- |
| Feedback language | Five lookup tools were initialized with the default Chinese data. | English city names could raise a lookup error before the agent received feedback. | Select the language from each query and cache each tool by class and language. Give a diagnostic for unsupported cities. |
| Personal constraints | A Chinese city could inherit the language of a preceding English query. | Restaurant, hotel and attraction concepts could use the wrong data. | Resolve both Chinese and English city names explicitly. |
| Transport feedback | The feedback code expected a single transfer dictionary or the string `empty`. Saved plans use lists of legs. | Valid transfers could produce format errors, and an unavailable compact route could cause an indexing error. | Use the official transport, time and location checks for lists. Retain compact transfers for planner feedback and check the route before computing the fare. |
| Batch feedback | The module referenced undefined checker functions. | The batch entry point could fail before evaluating any plan. | Delegate to the symbolic evaluator and retain its three return values. |
| Attraction tickets | Direct equality rejected floating-point noise. Binary arithmetic could also move the inclusive total-cost boundary. | Equivalent prices and totals at the boundary could receive different results. | The agent and evaluator share the same comparisons. The unit-price tolerance is 0.000001 yuan. The 0.1 yuan total-cost allowance uses a 0.000000001 yuan margin at its boundary. A one-cent unit-price error remains a violation. |

### Verification

Run `python -m unittest discover -s tests` with the Chinese and English sandboxes installed. The combined checkout of #37, #38 and #39 passed 97 tests including six tests in `test_feedback_language_and_prices.py`.

The 143 fractional prices in each language passed both attraction checks. The two planners generated 572 activities that satisfied both output schemas. Both schemas already accept numeric prices. Each integer truncation was rejected by the official price check.

For 100 English competition plans and 16 Chinese sample plans, feedback accepted both the saved leg lists and their compact equivalents. The official batch check passed all 116 for commonsense constraints. Separate mutations of 114 attraction prices, 106 hotel prices, 108 dinner prices, 116 intercity fares and 114 local transport costs were all detected. These checks cover feedback and commonsense constraints only.

### Comparing archived plans

Record the evaluator revision and sandbox version with published scores. Reassessing the same 100 archived English plans from f445e00 and sandbox 885c7dad14 yielded 99 commonsense passes originally, 55 with #38 and the original sandbox, and 30 with #38 and sandbox d353fab. The changed checks include fractional ticket prices. Updates to place data can also change the route returned for a saved transfer. Keep historical results associated with their original versions.
