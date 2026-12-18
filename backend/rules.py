"""Engineering compatibility rules per part category.

eq   : these specs must be exactly equal for a part to be a possible substitute
ge   : the substitute's value must be greater than or equal to the requested value
note : differences that do not block a substitute but must be shown to the engineer

These rules decide only whether a part is worth showing as a *possible*
alternative. PartBridge AI never certifies interchangeability: a qualified
engineer always approves a non-exact part.
"""

COMPAT = {
    "bearing": {"eq": ["inner_mm", "outer_mm", "width_mm"], "ge": ["dynamic_load_kN"], "note": ["seal"]},
    "v_belt": {"eq": ["section", "length_in"], "ge": [], "note": []},
    "temp_sensor": {"eq": ["sensor_type"], "ge": ["max_temp_c"], "note": []},
    "prox_sensor": {"eq": ["thread", "output"], "ge": ["range_mm"], "note": []},
    "pressure_sensor": {"eq": ["output"], "ge": ["max_bar"], "note": []},
    "solenoid_valve": {"eq": ["size_in", "coil_v"], "ge": ["max_bar"], "note": []},
    "ball_valve": {"eq": ["size_in", "connection"], "ge": ["max_bar"], "note": []},
    "contactor": {"eq": ["coil_v", "poles"], "ge": ["current_a"], "note": []},
}

CATEGORY_LABELS = {
    "bearing": "Bearing",
    "v_belt": "V-belt",
    "temp_sensor": "Temperature sensor",
    "prox_sensor": "Proximity sensor",
    "pressure_sensor": "Pressure transmitter",
    "solenoid_valve": "Solenoid valve",
    "ball_valve": "Ball valve",
    "contactor": "Contactor",
}

SPEC_LABELS = {
    "inner_mm": ("inner diameter", "mm"),
    "outer_mm": ("outer diameter", "mm"),
    "width_mm": ("width", "mm"),
    "dynamic_load_kN": ("load rating", "kN"),
    "seal": ("seal", ""),
    "section": ("belt section", ""),
    "length_in": ("belt length", "in"),
    "sensor_type": ("sensor type", ""),
    "max_temp_c": ("max temperature", "°C"),
    "thread": ("thread size", ""),
    "output": ("output", ""),
    "range_mm": ("sensing range", "mm"),
    "max_bar": ("pressure rating", "bar"),
    "size_in": ("size", "in"),
    "coil_v": ("coil voltage", ""),
    "connection": ("connection", ""),
    "poles": ("poles", ""),
    "current_a": ("current rating", "A"),
}


def fmt_spec(key, value):
    label, unit = SPEC_LABELS.get(key, (key, ""))
    if value is None:
        return f"{label} not stated"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{label} {value}{(' ' + unit) if unit and unit not in ('°C',) else unit}"


def check_compat(category, target_specs, row_specs):
    """Compare a stock row's specs with the requested specs.

    Returns (ok, reasons, notes):
      ok      False if any hard rule fails
      reasons list of human-readable failure reasons
      notes   list of things the engineer must check (unknown or differing soft specs)
    """
    rule = COMPAT.get(category)
    reasons, notes = [], []
    if rule is None:
        return False, ["no compatibility rule for this category"], notes
    for key in rule["eq"]:
        want = target_specs.get(key)
        have = row_specs.get(key)
        if want is None:
            continue
        if have is None:
            notes.append(fmt_spec(key, None) + " on this record")
        elif str(have).upper() != str(want).upper():
            label = SPEC_LABELS.get(key, (key, ""))[0]
            reasons.append(f"{label} {fmt_val(key, have)} ≠ {fmt_val(key, want)} needed")
    for key in rule["ge"]:
        want = target_specs.get(key)
        have = row_specs.get(key)
        if want is None:
            continue
        if have is None:
            notes.append(fmt_spec(key, None) + " on this record")
        elif float(have) < float(want):
            label = SPEC_LABELS.get(key, (key, ""))[0]
            reasons.append(f"{label} {fmt_val(key, have)} < {fmt_val(key, want)} needed")
    for key in rule["note"]:
        want = target_specs.get(key)
        have = row_specs.get(key)
        if want is None and have is None:
            continue
        if want is None:
            notes.append(f"{SPEC_LABELS[key][0]} is {have}; request did not say which {SPEC_LABELS[key][0]} is needed")
        elif have is None:
            notes.append(f"{SPEC_LABELS[key][0]} not stated on this record (need {want})")
        elif str(have).upper() != str(want).upper():
            notes.append(f"{SPEC_LABELS[key][0]} differs: {have} instead of {want}")
    return len(reasons) == 0, reasons, notes


def fmt_val(key, v):
    unit = SPEC_LABELS.get(key, (key, ""))[1]
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if unit == "°C":
        return f"{v}°C"
    return f"{v} {unit}".strip()
