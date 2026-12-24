import os
import time

project_root_path = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)


class CompareError(Exception):
    pass


preference_list = [
    "convenient transportation",
    "convenient restaurants",
    "close to poi",
    "less walk",
    "more cost on meals",
    "more cost on hotel",
    "more cost on attractions",
    "less cost on meals",
    "less cost on hotel",
    "less cost on attractions",
    "less total cost",
    "easy trip",
    "more attractions",
    "more indoor attractions",
    "more outdoor attractions",
    "more popular attractions",
    "more unpopular attractions",
]
min_best_list = [
    "convenient transportation",
    "convenient restaurants",
    "close to poi",
    "less walk",
    "more outdoor attractions",
    "more unpopular attractions",
    "less cost on meals",
    "less cost on hotel",
    "less cost on attractions",
    "less total cost",
]

max_best_list = [
    "more cost on meals",
    "more cost on hotel",
    "more cost on attractions",
    "easy trip",
    "more attractions",
    "more indoor attractions",
    "more popular attractions",
]

func_result_name_list = [
    "convenient_transport",
    "convenient_restaurant",
    "near_poi",
    "less_walk",
    "meal_cost_ratio",
    "accommodation_cost_ratio",
    "attraction_cost_ratio",
    "total_cost",
    "attraction_satisfaction",
    "attraction_count",
    "indoor_attraction_ratio",
    "popular_attraction_ratio",
]


def get_funcname_by_preference(preference: str):
    if preference == "convenient transportation":
        return "convenient_transport"
    elif preference == "convenient restaurants":
        return "convenient_restaurant"
    elif preference == "close to poi" or preference == "close to":
        return "near_poi"
    elif preference == "less walk":
        return "less_walk"
    elif preference == "more cost on meals":
        return "meal_cost_ratio"
    elif preference == "more cost on hotel":
        return "accommodation_cost_ratio"
    elif preference == "more cost on attractions":
        return "attraction_cost_ratio"
    elif preference == "less cost on meals":
        return "meal_cost_ratio"
    elif preference == "less cost on hotel":
        return "accommodation_cost_ratio"
    elif preference == "less cost on attractions":
        return "attraction_cost_ratio"
    elif preference == "less total cost":
        return "total_cost"
    elif preference == "easy trip":
        return "attraction_satisfaction"
    elif preference == "more attractions":
        return "attraction_count"
    elif preference == "more indoor attractions":
        return "indoor_attraction_ratio"
    elif preference == "more outdoor attractions":
        return "indoor_attraction_ratio"
    elif preference == "more popular attractions":
        return "popular_attraction_ratio"
    elif preference == "more unpopular attractions":
        return "popular_attraction_ratio"
    else:
        raise CompareError("No such preference {}".format(preference))


def get_rank_with_value(value_list, best_type: str):
    import pandas as pd

    if best_type not in ("max", "min"):
        raise CompareError("best_type should be 'max' or 'min'")

    values = pd.Series(value_list)
    # The preference evaluator reserves -1 for unavailable results.
    unavailable = values == -1
    valid_values = values.mask(unavailable)
    ranks = valid_values.rank(ascending=best_type == "min", method="min")
    ranks.loc[unavailable] = valid_values.count() + 1
    return ranks.tolist()


def load_query(query_id_list):
    from chinatravel.evaluation.utils import load_json_file

    query_data = {}
    data_dir = os.path.join(project_root_path, "chinatravel/data")
    data_dir_list = os.listdir(data_dir)
    for dir in data_dir_list:
        split_dir_path = os.path.join(data_dir, dir)
        if not os.path.isdir(split_dir_path):
            continue
        file_list = os.listdir(split_dir_path)
        for file in file_list:
            query_id = file.split(".")[0]
            if query_id in query_id_list:
                query_data[query_id] = load_json_file(os.path.join(data_dir, dir, file))
    return query_data


def _read_scores(root, split, method, query_ids):
    import pandas as pd

    path = root / f"splits_{split}" / method / "preference.csv"
    frame = pd.read_csv(path, dtype={"data_id": str}).set_index("data_id", verify_integrity=True)
    missing = set(query_ids) - set(frame.index)
    if missing:
        raise CompareError(f"{path} lacks {len(missing)} query results")
    return frame


def _metrics(query, split, use_concept):
    if use_concept:
        program = query["preference_py"]
        if isinstance(program, list):
            program = program[0]
        operator, name = program.splitlines()[0].split()
        direction = {"maximize": "max", "minimize": "min", "max": "max", "min": "min"}
        if operator not in direction:
            raise CompareError(f"Unknown preference operator: {operator}")
        # Different splits can use the same result variable for different metrics.
        yield f"{split}/{name}", "concept", direction[operator]
        return

    preferences = query["preference_en"]
    if isinstance(preferences, str):
        preferences = [preferences]
    for preference in preference_list:
        if preference == "close to poi":
            if not any("close to" in item for item in preferences):
                continue
        elif preference not in preferences:
            continue
        direction = "max" if preference in max_best_list else "min"
        yield preference, get_funcname_by_preference(preference), direction


def rank(method_list, split_list, lang="zh", results_dir=None):
    from pathlib import Path
    from types import SimpleNamespace

    import pandas as pd

    from chinatravel.data.load_datasets import load_query as load_split

    root = Path(results_dir) if results_dir else Path("eval_res")
    if results_dir is None and not root.exists():
        root = Path(project_root_path) / "chinatravel" / "eval" / "eval_res"

    scores = {method: {} for method in method_list}
    if not scores or len(scores) != len(method_list):
        raise CompareError("Provide a nonempty list of distinct methods")
    for split in dict.fromkeys(split_list):
        query_ids, queries = load_split(SimpleNamespace(splits=split, lang=lang))
        frames = [_read_scores(root, split, method, query_ids) for method in method_list]
        formats = {"concept" in frame.columns for frame in frames}
        if len(formats) != 1:
            raise CompareError(f"Inconsistent preference formats for {split}")
        use_concept = formats.pop()
        if not use_concept:
            for metrics in scores.values():
                for preference in preference_list:
                    metrics.setdefault(preference, [])
        for uid in query_ids:
            for label, column, direction in _metrics(queries[uid], split, use_concept):
                values = [frame.at[uid, column] for frame in frames]
                # Empty CSV cells represent failed evaluations.
                values = [-1 if pd.isna(value) else float(value) for value in values]
                ranks = get_rank_with_value(values, direction)
                for method, position in zip(method_list, ranks):
                    scores[method].setdefault(label, []).append(position)

    rows = []
    for method, metrics in scores.items():
        positions = [position for group in metrics.values() for position in group]
        if not positions:
            raise CompareError("No matching preferences in the requested splits")
        row = {"method": method}
        for label, group in metrics.items():
            row[label] = sum(group) / len(group) if group else -1
        row["avg"] = sum(positions) / len(positions)
        rows.append(row)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    import argparse

    from chinatravel.agent.load_model import build_method_name, resolve_llm_name

    parser = argparse.ArgumentParser()
    parser.add_argument("--splits", "-s", type=str, default="preference0_base50")
    parser.add_argument(
        "--methods",
        "-m",
        type=str,
        default="",
        help="Comma-separated result directory names to rank.",
    )
    parser.add_argument(
        "--llm",
        "-l",
        type=str,
        default=None,
        help="Model name used to derive default method names when --methods is omitted.",
    )
    parser.add_argument("--lang", "--locale", choices=["zh", "en"], default="zh")
    parser.add_argument("--results-dir", default=None)
    args = parser.parse_args()

    if args.methods:
        method_list = [method.strip() for method in args.methods.split(",") if method.strip()]
    else:
        resolved_llm_name = resolve_llm_name(args.llm)
        if not resolved_llm_name:
            parser.error(
                "--methods is required unless --llm or CHINATRAVEL_OPENAI_MODEL/OPENAI_MODEL is set."
            )
        method_list = [
            build_method_name("LLMNeSy", resolved_llm_name, lang=args.lang),
            build_method_name("ReAct", resolved_llm_name, lang=args.lang),
            build_method_name("ReAct0", resolved_llm_name, lang=args.lang),
            build_method_name("TPCAgent", resolved_llm_name, lang=args.lang),
        ]
    split_list = [split.strip() for split in args.splits.split(",") if split.strip()]
    rank_res = rank(method_list, split_list, lang=args.lang, results_dir=args.results_dir)
    print(rank_res)
    file_name = f"rank_{time.strftime('%Y%m%d%H%M%S')}.csv"
    file_path = os.path.join(
        project_root_path, "chinatravel", "eval", "rank_preference", file_name
    )
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    rank_res.to_csv(file_path, index=False)
