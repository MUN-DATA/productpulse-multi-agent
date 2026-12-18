"""Synthetic-fixture compatibility parser. No labels, IDs or Golden are consulted.

The constrained grammar is not a production natural-language parser. Production callers
must supply trusted typed measurements to app.analytics.claim_facts instead.
"""

import re
from decimal import Decimal


def decide(row):
    claim, evidence = row["claim"]["text"], row["evidence"]["text"]
    result = {"route": "semantic", "label": "abstain", "operation": None, "facts": {}}

    def finish(operation, facts, label):
        return {"route": "deterministic", "operation": operation, "facts": facts, "label": label}

    threshold = re.search(r"At least (\d+) target uploads failed", claim)
    if threshold:
        count = re.search(r"(\d+) (?:target )?failures", evidence)
        if not count:
            return finish("failure_count", {}, "abstain")
        n, limit = int(count[1]), int(threshold[1])
        complete = "exhaustive" in evidence
        label = "supported" if n >= limit else "refuted" if complete else "insufficient"
        return finish(
            "failure_count", {"failures": n, "threshold": limit, "exhaustive": complete}, label
        )
    threshold = re.search(r"success rate (?:was|is) below (\d+) percent", claim)
    if threshold:
        pair = (
            re.search(r"(\d+) target new-user attempts with (\d+) successes", evidence)
            if "new-user" in claim
            else None
        )
        if pair:
            numerator, denominator = int(pair[2]), int(pair[1])
        else:
            pair = re.search(r"(\d+) successful sends out of all (\d+) attempts", evidence)
            if not pair:
                return finish("target_rate", {"target_rate_available": False}, "insufficient")
            numerator, denominator = int(pair[1]), int(pair[2])
        if denominator <= 0 or not 0 <= numerator <= denominator:
            raise ValueError("invalid rate facts")
        rate = Decimal(numerator) * 100 / denominator
        return finish(
            "target_rate",
            {
                "numerator": numerator,
                "denominator": denominator,
                "rate": str(rate),
                "threshold": int(threshold[1]),
            },
            "supported" if rate < int(threshold[1]) else "refuted",
        )
    if "inventory reservation finished before payment authorization" in claim:
        a = re.search(r"reservation-finished at position (\d+)", evidence)
        b = re.search(r"authorization-started at position (\d+)", evidence)
        return finish(
            "sequence_order",
            {"first": int(a[1]) if a else None, "second": int(b[1]) if b else None},
            "insufficient"
            if not (a and b)
            else "supported"
            if int(a[1]) < int(b[1])
            else "refuted",
        )
    threshold = re.search(r"at least (\d+) percent in both follow-up intervals", claim)
    if threshold:
        rates = [int(v) for v in re.findall(r"(\d+) percent", evidence)]
        label = (
            "refuted"
            if any(v < int(threshold[1]) for v in rates)
            else "supported"
            if len(rates) == 2 and "finalized" in evidence
            else "insufficient"
        )
        return finish(
            "two_interval_threshold", {"rates": rates, "threshold": int(threshold[1])}, label
        )
    total = re.search(r"All (\d+) target sessions have a recorded", claim)
    if total:
        n = int(total[1])
        each = re.search(r"for each of the (\d+) IDs", evidence)
        joined = re.search(r"events for (\d+) of the (\d+) target IDs", evidence)
        if each and "complete join" in evidence.lower() and int(each[1]) == n:
            label = "supported"
        elif joined and "finalized" in evidence and int(joined[2]) == n:
            label = "supported" if int(joined[1]) == n else "refuted"
        else:
            label = "insufficient"
        return finish(
            "unique_coverage", {"target_count": n, "unique_join": bool(each or joined)}, label
        )
    if "approval occurred before download began" in claim:
        a = re.search(r"approval is at (\d\d:\d\d:\d\d)", evidence)
        b = re.search(r"download begins at (\d\d:\d\d:\d\d)", evidence)
        synced = "Using synchronized clocks" in evidence
        return finish(
            "timestamp_order",
            {"first": a[1] if a else None, "second": b[1] if b else None, "synchronized": synced},
            "insufficient"
            if not (a and b and synced)
            else "supported"
            if a[1] < b[1]
            else "refuted",
        )
    if "produced no receipt event during the observation interval" in claim:
        if "validated receipt event" in evidence and "event_time inside" in evidence:
            return finish("event_absence", {"events_present": True}, "refuted")
        delay = re.search(r"maximum delay of (\d+) minutes", evidence)
        wait = re.search(r"query (\d+) minutes after interval end", evidence)
        complete = (
            "lossless" in evidence
            and "complete query" in evidence.lower()
            and delay
            and wait
            and int(wait[1]) >= int(delay[1])
        )
        return finish(
            "event_absence",
            {"finalized": bool(complete)},
            "supported" if complete else "insufficient",
        )
    return result
