"""Mark which loops are explained by public infrastructure.

Reads loops.json, applies the labels in labels.py, and writes the classification
back into loops.json. A loop touching a labelled router, bridge, treasury or the
zero address is marked explained_by_routing: money passing through shared
infrastructure, not a ring of cooperating accounts. Everything else is left
standing, with its unidentified members named as unidentified.
"""
import json

import labels

PATH = "loops.json"


def main():
    data = json.load(open(PATH))
    routed, survivors = [], []
    for index, loop in enumerate(data["loops"], start=1):
        info = labels.explain(loop["accounts"])
        record = dict(loop, index=index, **info)
        (routed if info["explained_by_routing"] else survivors).append(record)

    data["labels"] = {
        address: {"name": name, "source": source, "kind": kind}
        for address, (name, source, kind) in labels.LABELS.items()
    }
    data["loops_explained_by_routing"] = len(routed)
    data["loops_with_no_labelled_infrastructure"] = len(survivors)
    data["loops"] = [dict(loop, index=index) for index, loop in enumerate(data["loops"], start=1)]
    data["classification"] = {
        "explained_by_routing": routed,
        "no_labelled_infrastructure": survivors,
    }
    json.dump(data, open(PATH, "w"), indent=2)
    print("explained by routing", len(routed), "| no labelled infrastructure", len(survivors))


if __name__ == "__main__":
    main()
