"""Which of the three groups a candidate is in. Code decides this from the saved outcomes; there is no score."""

ORDER = ["met", "check", "not_met"]


def group(results):
    """`results` are the CV-checked rules of one check: dicts with kind and outcome."""
    must = {r["outcome"] for r in results if r["kind"] == "must"}
    # No must-have looked at at all is not the same as all of them met.
    name = "not_met" if "not met" in must else "check" if "unclear" in must or not must else "met"
    good = [r["outcome"] for r in results if r["kind"] == "good"]
    return {"group": name, "good_met": good.count("met"), "good_total": len(good)}


def sort_key(candidate):
    """Groups first, then most good-to-haves met, then who arrived first. Unchecked candidates come last."""
    place = ORDER.index(candidate["group"]) if candidate["group"] else len(ORDER)
    return place, -candidate["good_met"], candidate["id"]
