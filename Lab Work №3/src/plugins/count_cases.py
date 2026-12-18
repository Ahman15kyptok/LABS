from collections import Counter


def run(events: list[dict[str, str]]) -> dict[str, int]:
    unique_pairs = {(event["case"], event["activity"]) for event in events}
    return dict(Counter(activity for _, activity in unique_pairs))
