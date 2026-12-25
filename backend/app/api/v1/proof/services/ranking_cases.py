"""
File:    app/api/v1/proof/services/ranking_cases.py
Feature: Proof (9)
Purpose: 20 made-up mornings with late money. In each one people can look at only one account first. The CLEM team wrote
         them, not an outside person, and the amounts were fixed before the first run.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Late:
    amount: float  # in millions
    minutes: int  # how late it is now
    history: tuple[int, int]  # past receipts that were this late: how many, and how many of them never came in time
    comes: bool  # what really happened later


@dataclass(frozen=True)
class Account:
    name: str
    cash: float  # in millions
    late: tuple[Late, ...]
    payment: float | None  # in millions. None: nothing leaves this account today
    due: str = "14:30"
    fixed: bool = True


@dataclass(frozen=True)
class Morning:
    story: str
    accounts: tuple[Account, ...]


def _late(amount: float, minutes: int, seen: int, missed: int, comes: bool) -> Late:
    return Late(amount, minutes, (seen, missed), comes)


MORNINGS = (
    Morning("The largest late receipt hurts nothing", (
        Account("A", 20, (_late(9, 30, 40, 10, False),), 5), Account("B", 5, (_late(6, 30, 20, 14, False),), 8))),
    Morning("The oldest late receipt hurts nothing", (
        Account("A", 10, (_late(2, 120, 20, 15, False),), 4), Account("B", 1, (_late(3, 25, 20, 9, False),), 3))),
    Morning("Two small receipts break one payment together", (
        Account("A", 12, (_late(3, 30, 20, 12, False), _late(4, 30, 20, 12, False)), 14),
        Account("B", 9, (_late(8, 30, 20, 12, False),), 6))),
    Morning("The largest one is also the dangerous one", (
        Account("A", 2, (_late(10, 45, 20, 12, False),), 9), Account("B", 8, (_late(1, 45, 20, 12, False),), 3))),
    Morning("The oldest one is also the dangerous one", (
        Account("A", 1, (_late(2, 95, 20, 17, False),), 3), Account("B", 7, (_late(5, 20, 40, 4, True),), 6))),
    Morning("Both accounts are short, one by much more", (
        Account("A", 1, (_late(2, 40, 20, 12, False),), 2), Account("B", 1, (_late(9, 35, 20, 12, False),), 9))),
    Morning("A payment that can be late against a fixed one", (
        Account("A", 1, (_late(7, 40, 20, 12, False),), 7, fixed=False),
        Account("B", 2, (_late(4, 30, 20, 12, False),), 5))),
    Morning("A bank that is always late, but always comes", (
        Account("A", 1, (_late(8, 60, 60, 1, True),), 8), Account("B", 2, (_late(3, 30, 20, 13, False),), 4))),
    Morning("A bank without history", (
        Account("A", 3, (_late(3, 20, 0, 0, False),), 5), Account("B", 1, (_late(6, 30, 60, 2, True),), 6))),
    Morning("Nothing leaves the account with the most late money", (
        Account("A", 4, (_late(15, 50, 20, 10, False),), None), Account("B", 1, (_late(2, 20, 20, 10, False),), 2))),
    Morning("Two fixed deadlines, and the later one costs more", (
        Account("A", 1, (_late(8, 30, 20, 12, False),), 7, due="16:30"),
        Account("B", 1, (_late(5, 30, 20, 12, False),), 5, due="13:55"))),
    Morning("The good bank fails this time", (
        Account("A", 1, (_late(9, 30, 60, 2, False),), 9), Account("B", 1, (_late(3, 30, 20, 13, True),), 3))),
    Morning("One of two late receipts is enough", (
        Account("A", 9, (_late(5, 30, 20, 8, True), _late(6, 30, 20, 8, False)), 13),
        Account("B", 1, (_late(2, 20, 20, 8, False),), 2))),
    Morning("Small money with a large gap behind it", (
        Account("A", 1, (_late(4, 30, 20, 11, False),), 5), Account("B", 30, (_late(12, 30, 20, 11, False),), 8))),
    Morning("Three late receipts, all needed", (
        Account("A", 2, (_late(2, 30, 20, 7, True), _late(2, 30, 20, 7, False), _late(2, 30, 20, 7, True)), 8),
        Account("B", 6, (_late(7, 70, 20, 7, False),), 4))),
    Morning("Both would fail, and the smaller loss has the worse history", (
        Account("A", 1, (_late(10, 30, 20, 6, False),), 10), Account("B", 1, (_late(2, 30, 20, 18, False),), 2))),
    Morning("The dangerous money comes after all", (
        Account("A", 1, (_late(5, 60, 20, 14, True),), 5), Account("B", 2, (_late(3, 25, 20, 9, False),), 4))),
    Morning("Late money on an account that is paid already", (
        Account("A", 6, (_late(11, 110, 20, 16, False),), 6), Account("B", 1, (_late(3, 40, 20, 11, False),), 3.5))),
    Morning("Short by a small amount, with a fixed deadline", (
        Account("A", 6.9, (_late(1, 30, 20, 10, False),), 7),
        Account("B", 1, (_late(9, 30, 20, 10, False),), 8, fixed=False))),
    Morning("Nobody gets it right by age or by size", (
        Account("A", 15, (_late(8, 90, 20, 12, False),), 6), Account("B", 9, (_late(7, 40, 20, 12, False),), 5),
        Account("C", 1, (_late(2, 25, 20, 12, False),), 2.5))),
)
