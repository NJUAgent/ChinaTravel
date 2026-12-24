# Preference evaluation and ranking repair log

Reference implementation [f445e00](https://github.com/NJUAgent/ChinaTravel/commit/f445e00).

| Area | Cause | Effect | Implementation |
| --- | --- | --- | --- |
| Unavailable scores | Assigning to the loop variable left the pandas Series unchanged. | Minimizing [-1, 5, 10] awarded first place to the missing score. | Rank valid values first with minimum tied rank, then give -1 the valid count plus one. The example ranks are [3, 1, 2]. All unavailable methods tie. The CSV reader treats empty results as unavailable. |
| Multiple splits | The UID list was reinitialized on each iteration. | Earlier splits could be discarded or trigger missing-key errors. | Load each split with the evaluation loader and rank its methods together. Separate identical UIDs across splits and average the per-query ranks. |
| Result format | The reader expected legacy named columns in a different results directory. The evaluator writes a concept column under eval_res. | Current preference outputs could not be ranked directly. | Read the operator and metric from preference_py for concept files. Include the split in the column label. Support legacy results and an explicit --results-dir. Reject mixed formats and missing rows. |
| Legacy preference direction | Outdoor and unpopular labels maximized indoor share and popularity, respectively. | The two preferences rewarded the opposite property. | Minimize both proxy values. The six current preference programs retain their own declared directions. |
| Legacy trip duration | A present but empty transfers list counted as a trip. | A 30-minute trip plus an activity with no travel averaged 15 minutes. | Count only activities with transport legs, as in preference1_base50. This example now averages 30 minutes. Meal access time still includes meals without travel. |
| Legacy hotel distance | Each successive overnight stay replaced the preceding hotel. Missing routes were indexed directly. | Earlier stays had no weight and failed routes could stop evaluation. | Average over all recorded overnight stays and target points. A pair of stays at distances 2 and 6 averages 4. Return -1 if a required distance is unavailable. |
| Undefined legacy scores | Empty denominators or absent indoor and popularity annotations reached arithmetic or direct indexing. | One unavailable metric could interrupt the remaining metrics. | Use the established -1 marker when a denominator or required annotation is unavailable. |

## Verification

Run `python -m unittest discover -s tests` from the repository root. This branch passed 66 tests including `test_preference_ranking.py` and `test_preference_splits.py`.

For the six public preference splits, 50 queries each, three controlled score columns contained 1, 2 and -1. Two splits maximize and four minimize. Mean ranks were 4/3, 5/3 and 3. A separate check evaluated 30 same-city preference programs against the repository day3 plan and produced 30 numeric results. These checks use controlled inputs and do not measure submitted methods.
