from typing import Protocol

from .models import Counts, Difference


class ComparisonRule(Protocol):
    def compare(self, actual: Counts, expected: Counts) -> list[Difference]:
        """Вернуть все расхождения. Пустой список означает совпадение."""
        ...


class ExactCounts:
    """Сравнение частот по действиям независимо от порядка строк."""

    def compare(self, actual: Counts, expected: Counts) -> list[Difference]:
        return [
            Difference(activity=activity, expected=expected.get(activity), actual=actual.get(activity))
            for activity in sorted(expected.keys() | actual.keys())
            if expected.get(activity) != actual.get(activity)
        ]
