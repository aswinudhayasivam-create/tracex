"""Mark which loops pass through shared public infrastructure.

Reads loops.json, applies the labels in labels.py, and writes the result back. A
labelled router or bridge in a loop makes ordinary routing likely. It does not
prove it, and a loop without one is not evidence of laundering.
"""
import json

import labels

PATH = "loops.json"


def main():
    data = json.load(open(PATH))
    # Start from the bare result, so running this twice gives the same file.
    for old in ("labels", "classification", "loops_explained_by_routing",
                "loops_with_no_labelled_infrastructure", "loops_with_shared_infrastructure",
                "loops_without_shared_infrastructure"):
        data.pop(old, None)
    keep = ("accounts", "length", "min_repeat", "ordered_passes", "members_with_code")
    data["loops"] = [{k: x[k] for k in keep if k in x} for x in data["loops"]]
    routed, survivors = [], []
    for index, loop in enumerate(data["loops"], start=1):
        info = labels.explain(loop["accounts"])
        record = dict(loop, index=index, **info)
        (routed if info["contains_shared_infrastructure"] else survivors).append(record)

    data["labels"] = {
        address: {"name": name, "source": source, "kind": kind}
        for address, (name, source, kind) in labels.LABELS.items()
    }
    data["loops_with_shared_infrastructure"] = len(routed)
    data["loops_without_shared_infrastructure"] = len(survivors)
    data["loops"] = [dict(loop, index=index) for index, loop in enumerate(data["loops"], start=1)]
    data["classification"] = {
        "contains_shared_infrastructure": routed,
        "without_shared_infrastructure": survivors,
    }
    with open(PATH, "w") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
    print("with shared infrastructure", len(routed), "| without", len(survivors))


if __name__ == "__main__":
    main()
