"""Deterministic, offline task generator for the next trace holdout cohort."""
from __future__ import annotations

import random


LEDGER_SPEC = (
    "Start with balance {initial}, fees 0, declines 0, and peak equal to the initial balance. "
    "Positive events credit the balance. Each negative event is a debit of its magnitude plus "
    "a fee of 1. Accept a debit only when the balance covers both the debit and fee. On an "
    "accepted debit, subtract the debit and fee, and add 1 to fees. Otherwise decline it once "
    "and leave the balance unchanged. Peak is the maximum balance including the initial balance."
)

WAREHOUSE_RULES = (
    "Discarded, fulfilled and shortages start at 0. A positive event is a delivery. Keep only as many delivered "
    "units as fit within capacity, and add all excess units to discarded. A negative event is "
    "demand for its magnitude. If the entire demand is in stock, subtract it from stock and add "
    "that amount to fulfilled. Otherwise leave stock and fulfilled unchanged and add exactly 1 "
    "to shortages. A zero event changes nothing. Return [stock, discarded, fulfilled, shortages]."
)


def _ledger(i: int, length: int, variant: int) -> dict:
    rng = random.Random(413900 + i)
    initial = rng.randint(13, 41)
    events = [-initial] + [rng.choice((2, 4, 7, 11, -3, -5, -9, -14, -21, -28))
                          for _ in range(length - 1)]
    check = "b+x>=0" if variant & 1 else "b+x>=1"
    charge = "b+=x" if variant & 2 else "b+=x-1"
    code = f"""def ledger(events):
    b,f,d,p={initial},0,0,{initial}
    for x in events:
        if x>0:
            b+=x
        elif {check}:
            {charge}
            f+=1
        else:
            d+=1
        p=max(p,b)
    return [b,f,d,p]"""

    def simulate(mode: int) -> list[int]:
        balance, fees, declines, peak = initial, 0, 0, initial
        for event in events:
            if event > 0:
                balance += event
            else:
                debit = -event
                accepted = balance >= debit + (0 if mode & 1 else 1)
                if accepted:
                    balance -= debit + (0 if mode & 2 else 1)
                    fees += 1
                else:
                    declines += 1
            peak = max(peak, balance)
        return [balance, fees, declines, peak]

    return {
        "id": i, "family": "ledger", "length": length, "variant": variant,
        "events": events, "spec": LEDGER_SPEC.format(initial=initial), "code": code,
        "fields": ["balance", "fees", "declines", "peak"],
        "target": simulate(0), "truth": simulate(variant),
    }


def _warehouse(i: int, length: int, variant: int) -> dict:
    rng = random.Random(413900 + i)
    capacity = rng.randint(14, 31)
    initial = rng.randint(3, capacity - 3)
    events = [capacity - initial, 3, -(capacity + 5)]
    events.extend(rng.choice((1, 2, 4, 7, 10, -1, -3, -5, -8, -13, -19))
                  for _ in range(length - len(events)))
    delivery = ("stock+=x" if variant & 1 else
                "kept=min(x,capacity-stock)\n            stock+=kept\n            discarded+=x-kept")
    shortage = ("fulfilled+=min(stock,demand)\n                shortages+=1"
                if variant & 2 else "shortages+=1")
    code = f"""def warehouse(events):
    stock,discarded,fulfilled,shortages={initial},0,0,0
    capacity={capacity}
    for x in events:
        if x>0:
            {delivery}
        elif x<0:
            demand=-x
            if stock>=demand:
                stock-=demand
                fulfilled+=demand
            else:
                {shortage}
    return [stock,discarded,fulfilled,shortages]"""

    def simulate(mode: int) -> list[int]:
        stock, discarded, fulfilled, shortages = initial, 0, 0, 0
        for event in events:
            if event > 0:
                if mode & 1:
                    stock += event
                else:
                    kept = min(event, capacity - stock)
                    stock += kept
                    discarded += event - kept
            elif event < 0:
                demand = -event
                if stock >= demand:
                    stock -= demand
                    fulfilled += demand
                else:
                    if mode & 2:
                        fulfilled += min(stock, demand)
                    shortages += 1
        return [stock, discarded, fulfilled, shortages]

    return {
        "id": i, "family": "warehouse", "length": length, "variant": variant,
        "events": events,
        "spec": f"Start with stock {initial} and capacity {capacity}. {WAREHOUSE_RULES}",
        "code": code, "fields": ["stock", "discarded", "fulfilled", "shortages"],
        "target": simulate(0), "truth": simulate(variant),
    }


def task(i: int) -> dict:
    """Return a scored task (0..143) or a smoke-only task (144..191)."""
    if type(i) is not int or not 0 <= i < 192:
        raise ValueError("task index must be an integer in [0, 192)")
    family = "ledger" if i % 2 == 0 else "warehouse"
    variant = (i // 2) % 4
    length = (12, 18, 24)[(i // 8) % 3]
    builder = _ledger if family == "ledger" else _warehouse
    return builder(i, length, variant)
