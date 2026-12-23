"""Public labels for the addresses in the Polygon slice.

Every label here was read off the address's own public page on PolygonScan on
23 December 2026, from the name tag the explorer shows in the page title and
header. Nothing is inferred from behaviour, and nothing is guessed because an
address "looks like" a router.

An address that is not in this file is unidentified. That is the default and it
stays the default until someone can name a source for it.
"""

# address -> (public name, source, kind)
LABELS = {
    "0x0000000000000000000000000000000000000000": (
        "Zero address",
        "mints and burns are recorded here; no contract code",
        "mint_burn",
    ),
    "0x67366782805870060151383f4bbff9dab53e5cd6": (
        "Uniswap V4: Pool Manager",
        "PolygonScan public name tag, read 23 Dec 2026",
        "router",
    ),
    "0x3c4829196bfadff4394726b45159aeaac6fcd41c": (
        "OKX Labs: DEX Router",
        "PolygonScan public name tag, read 23 Dec 2026",
        "router",
    ),
    "0xdc5634cb1a95d0d2bbd4600b79dab709ac6d78e2": (
        "DTR: Treasury",
        "PolygonScan public name tag, read 23 Dec 2026",
        "treasury",
    ),
    "0xfd78ee919681417d192449715b2594ab58f5d002": (
        "Circle CCTP: Token Minter V2",
        "PolygonScan public name tag, read 23 Dec 2026",
        "bridge",
    ),
}

# Shared plumbing that many unrelated people use. A treasury is not in this set:
# it is somebody's own account, so its label says who is in a loop, not why the
# loop happens.
INFRASTRUCTURE = {"router", "bridge", "mint_burn"}


def label(address: str):
    """(name, source, kind) for a known address, or None."""
    return LABELS.get((address or "").lower())


def is_infrastructure(address: str) -> bool:
    found = label(address)
    return bool(found) and found[2] in INFRASTRUCTURE


def explain(addresses) -> dict:
    """Which members are labelled, and whether any is shared infrastructure."""
    labelled = [
        {"address": a, "name": label(a)[0], "kind": label(a)[2]}
        for a in addresses
        if label(a)
    ]
    return {
        "labelled_members": labelled,
        "contains_shared_infrastructure": any(item["kind"] in INFRASTRUCTURE for item in labelled),
        "unidentified_members": [a for a in addresses if not label(a)],
    }
