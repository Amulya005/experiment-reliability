"""Additive metadata for multi-arm tests. No status certifies calibration."""


def reliability(target, p_value, reasons=(), *, degenerate=False, reference="asymptotic"):
    reasons = list(reasons)
    if p_value is None:
        status = "unavailable"
    elif degenerate:
        status = "degenerate"
    elif reasons:
        status = "caution"
    else:
        status = reference
    return {
        "status": status,
        "target": target,
        "reference": reference,
        "reason_codes": reasons,
        "inferential_p_value": None if status in {"degenerate", "unavailable"} else p_value,
        "equivalence_test": False,
    }
