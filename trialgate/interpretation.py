"""Summarize recorded inspection evidence without making policy decisions."""


def summarize_report(report):
    missing = report.get("missing", [])
    n = report["test_size"]
    coverage = {
        "predictions": [n - len(missing), n],
        "unexpected_predictions": len(report.get("unexpected", [])),
        "seen_metadata": [n - report["metadata"]["unseen"], n],
    }
    if "subgroups" in report:
        groups = report["subgroups"]
        minimum = report["policy"]["min_subgroup"]
        coverage["supported_subgroups"] = [
            sum(item["n"] >= minimum for item in groups.values()), len(groups)
        ]

    signals, unavailable, checks = [], {}, {}

    def record(key, item):
        if item.get("signal"):
            signals.append(key)
        if item.get("reasons"):
            unavailable[key] = item["reasons"]

    for key in ("metadata_test", "feature_tests", "classification", "probe", "reliance"):
        if key in report:
            item = report[key]
            checks[key] = item["status"]
            record(key, item)
    if "neighbors" in report:
        checks["neighbors"] = "REVIEW" if report["neighbors"] else "CHECKED"
    if "feature_tests" in report:
        family = report["feature_tests"]
        fields = family["fields"]
        for name, item in fields.items():
            record("feature/" + name, item)
        coverage["feature_tests"] = [
            sum(item["status"] == "ESTIMATED" for item in fields.values()), family["family_size"]
        ]
    if "probe" in report:
        coverage["probe_eligible"] = [report["probe"]["eligible"], report["probe"]["rows"]]
    if "subgroups" in report.get("classification", {}):
        slices = report["classification"]["subgroups"]
        for name, item in slices.items():
            record("interval/" + name, item)
        coverage["subgroup_intervals"] = [
            sum("hoeffding_95" in item for item in slices.values()), len(slices)
        ]

    steps = []
    if report["overlaps"]:
        steps.append("Trace shared IDs and hashes to source records before rebuilding the split.")
    if report["unknown"]:
        steps.append("Reconcile the inventory and check class and subgroup support.")
    flags = {warning.split("/")[0] for warning in report["warnings"]}
    if "high_accuracy" in flags:
        steps.append("Audit label access and rerun on an independent split.")
    if "accuracy_drop" in flags:
        steps.append("Review paired errors under the declared stress.")
    if "subgroup_gap" in flags:
        steps.append("Check subgroup counts and compare error patterns.")
    if "adjacent_vectors" in flags:
        steps.append("Inspect neighboring inputs for shared origin.")
    if signals or "metadata_lift" in flags:
        steps.append("Check feature availability and replicate on fresh independent groups.")
    if unavailable:
        steps.append("Review support and design requirements for each unavailable estimate.")
    return dict(
        policy_verdict=report["status"],
        shared_values={key: len(values) for key, values in report["overlaps"].items()},
        review_triggers=report["warnings"], missing_evidence=report["unknown"],
        optional_checks=checks, exploratory_signals=signals, unavailable=unavailable,
        coverage=coverage, investigations=steps,
    )


def print_summary(summary):
    print("Policy only | classification diagnostics cannot qualify a model")
    counts = summary["coverage"]
    for name, count in counts.items():
        value = "{}/{}".format(*count) if isinstance(count, list) else count
        print("Coverage", name, value)
    if summary["shared_values"]:
        print("Confirmed split overlap", *summary["shared_values"])
    if summary["review_triggers"]:
        print("Review triggers", *summary["review_triggers"])
    for issue in summary["missing_evidence"]:
        print("Missing evidence", issue)
    for key, status in summary["optional_checks"].items():
        print("Optional", key, status)
    for key in summary["exploratory_signals"]:
        print("Exploratory signal", key)
    for key, reasons in summary["unavailable"].items():
        print("Unavailable", key, *reasons)
    for step in summary["investigations"]:
        print("Investigate |", step)
