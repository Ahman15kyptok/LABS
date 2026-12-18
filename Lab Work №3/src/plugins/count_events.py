from collections import Counter


def run(events: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(event["activity"] for event in events))
