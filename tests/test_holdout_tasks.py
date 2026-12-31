import importlib
import random
import sys
from pathlib import Path

from scripts.ob_holdout_tasks import task


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
trace_dev = importlib.import_module("ob_trace_dev")
trace_pair = importlib.import_module("ob_trace_pair")


def trusted_ledger(events, initial, mode=0):
    balance, fees, declines, peak = initial, 0, 0, initial
    for event in events:
        if event > 0:
            balance += event
        else:
            debit = -event
            if balance >= debit + (0 if mode & 1 else 1):
                balance -= debit + (0 if mode & 2 else 1)
                fees += 1
            else:
                declines += 1
        peak = max(peak, balance)
    return [balance, fees, declines, peak]


def trusted_warehouse(events, initial, capacity, mode=0):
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


def test_cohort_index_layout_and_repeat_counts():
    tasks = [task(i) for i in range(144)]
    assert [t["family"] for t in tasks[:8]] == [
        "ledger", "warehouse", "ledger", "warehouse",
        "ledger", "warehouse", "ledger", "warehouse",
    ]
    assert [t["variant"] for t in tasks[:8]] == [0, 0, 1, 1, 2, 2, 3, 3]
    assert [tasks[i]["length"] for i in range(0, 24, 8)] == [12, 18, 24]
    for start in range(0, 144, 24):
        block = tasks[start:start + 24]
        for variant in range(4):
            for family in ("ledger", "warehouse"):
                for length in (12, 18, 24):
                    assert sum(t["variant"] == variant and t["family"] == family
                               and t["length"] == length for t in block) == 1
    for family in ("ledger", "warehouse"):
        for variant in range(4):
            for length in (12, 18, 24):
                assert sum(t["variant"] == variant and t["family"] == family
                           and t["length"] == length for t in tasks) == 6


def test_generator_is_deterministic_and_smoke_range_is_separate():
    for i in (0, 1, 24, 143, 144, 191):
        assert task(i) == task(i)
    assert task(144)["id"] == 144 and task(191)["id"] == 191
    for bad in (-1, 192, True, 1.0):
        try:
            task(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid index {bad!r}")


def test_task_schema_and_values_are_plain_integers_and_strings():
    expected_keys = {"id", "family", "length", "variant", "events", "spec",
                     "code", "fields", "target", "truth"}
    for i in range(192):
        item = task(i)
        assert set(item) == expected_keys
        assert type(item["id"]) is int and item["id"] == i
        assert item["family"] in ("ledger", "warehouse")
        assert type(item["length"]) is int and len(item["events"]) == item["length"]
        assert type(item["variant"]) is int and 0 <= item["variant"] < 4
        assert all(type(value) is int for value in item["events"] + item["target"] + item["truth"])
        assert isinstance(item["spec"], str) and isinstance(item["code"], str)
        assert all(isinstance(value, str) for value in item["fields"])


def test_generated_payloads_are_unique_across_scored_and_smoke_cohorts():
    generated = [task(i) for i in range(192)]
    payloads = [(t["family"], tuple(t["events"]), t["spec"], t["code"]) for t in generated]
    assert len(payloads) == len(set(payloads))
    earlier = set()
    for source, count in ((trace_dev.ledger, 12), (trace_pair.ledger, 24)):
        for i in range(count):
            events, code, _, _ = source(i)
            earlier.add((tuple(events), code))
    assert not ({(tuple(t["events"]), t["code"]) for t in generated} & earlier)


def test_truth_and_reference_match_independent_trusted_templates():
    for i in range(192):
        item = task(i)
        namespace = {}
        exec(compile(item["code"], "<generated trusted template>", "exec"), namespace)
        function = namespace["ledger" if item["family"] == "ledger" else "warehouse"]
        assert function(item["events"]) == item["truth"], i
        if item["family"] == "ledger":
            initial = int(item["code"].split("b,f,d,p=")[1].split(",", 1)[0])
            assert item["events"][0] == -initial
            expected = trusted_ledger(item["events"], initial)
        else:
            state = item["code"].split("stock,discarded,fulfilled,shortages=")[1].splitlines()[0]
            initial = int(state.split(",", 1)[0])
            capacity = int(item["code"].split("capacity=")[1].splitlines()[0])
            expected = trusted_warehouse(item["events"], initial, capacity)
        assert item["target"] == expected, i
        assert (item["variant"] == 0) == (item["target"] == item["truth"]), i


def test_seeded_events_and_code_do_not_reveal_variant_comments():
    for i in range(192):
        item = task(i)
        rng = random.Random(413900 + i)
        if item["family"] == "ledger":
            seeded_initial = rng.randint(13, 41)
            initial = int(item["code"].split("b,f,d,p=")[1].split(",", 1)[0])
            assert initial == seeded_initial
            expected = [-initial] + [rng.choice((2, 4, 7, 11, -3, -5, -9, -14, -21, -28))
                                     for _ in range(item["length"] - 1)]
        else:
            seeded_capacity = rng.randint(14, 31)
            seeded_initial = rng.randint(3, seeded_capacity - 3)
            capacity = int(item["code"].split("capacity=")[1].splitlines()[0])
            initial = int(item["code"].split("stock,discarded,fulfilled,shortages=")[1].split(",", 1)[0])
            assert (capacity, initial) == (seeded_capacity, seeded_initial)
            expected = [capacity - initial, 3, -(capacity + 5)]
            expected.extend(rng.choice((1, 2, 4, 7, 10, -1, -3, -5, -8, -13, -19))
                            for _ in range(item["length"] - len(expected)))
        assert item["events"] == expected, i
        assert "#" not in item["code"]
        assert "fault" not in item["code"].lower()
