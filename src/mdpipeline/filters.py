"""Folder filters (MD-261, MP-44 §4.1): what a source lets through, on top of the engine's ``hold`` action (MD-260).

A filter never deletes. A file it does not let through is not created yet (``hold`` with no target); a file that is already synced keeps its last copy
(``hold`` on its recorded target). Three filters, all optional, per folder source (``Source.filters``):

* ``settled_minutes`` (1..1440): a file counts when ``now - mtime >= N`` minutes. A future mtime is "not settled" for up to 24 h ahead, then it counts as
  settled, so a wrong clock cannot hold a file for ever.
* ``modified_after`` (``YYYY-MM-DD``, UTC): a file counts when its mtime is on or after that day.
* ``new_only`` (bool): "new" = first seen by this pipeline. A recorded file whose source changed keeps its copy.

The first filter a file fails decides its reason code. The codes are internal; ``REASON_TEXT`` is what a user reads (marketing wording, MM-206).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from .frontmatter import content_hash

KEYS = ("settled_minutes", "modified_after", "new_only")
JIRA_KEYS = ("status", "status_category", "priority")      # MD-262: Jira content filters; each is a list of names, any one matches, all filters must match
JIRA_MAX_VALUES, JIRA_MAX_LEN = 50, 100
SETTLED_RANGE = (1, 1440)
FUTURE_LIMIT_SECONDS = 24 * 3600

FILTERED_OUT = "filtered-out"
WAITING = "waiting-to-settle"
NEW_ONLY = "update-not-synced-new-only"
KEPT = "kept-no-longer-matches"

# MM-206: one plain sentence each (what happened, and why); no internal words.
REASON_TEXT = {
    FILTERED_OUT: "Not brought in. It does not match your filter.",
    WAITING: "Waiting. It changed recently, so it syncs once it has stopped changing.",
    NEW_ONLY: "Kept as it was. Only new files are brought in, so this change is not synced.",
    KEPT: "Kept. Already synced, but it no longer matches your filter.",
}


def keys_for(kind: str) -> tuple[str, ...]:
    return JIRA_KEYS if kind == "jira" else KEYS


def clean(filters: dict | None, kind: str = "folder") -> dict:
    """Only the known keys with a real value (a filter that is off is simply absent)."""
    out = {}
    for key in keys_for(kind):
        value = (filters or {}).get(key)
        if kind == "jira":
            if value:
                out[key] = value
        elif key == "new_only":
            if value is True:
                out[key] = True
        elif value not in (None, "", False):
            out[key] = value
    return out


def validate(filters: dict | None, kind: str = "folder") -> list[str]:
    """Messages for a filter that cannot work (empty list = fine). One cause and one next step each."""
    if kind == "jira":
        return _validate_jira(filters)
    problems = []
    for key in (filters or {}):
        if key not in KEYS:
            problems.append(f"Unknown filter '{key}'. Use one of: {', '.join(KEYS)}.")
    n = (filters or {}).get("settled_minutes")
    if n is not None and (isinstance(n, bool) or not isinstance(n, int) or not SETTLED_RANGE[0] <= n <= SETTLED_RANGE[1]):
        problems.append(f"'Settled for' must be a whole number of minutes from {SETTLED_RANGE[0]} to {SETTLED_RANGE[1]}.")
    d = (filters or {}).get("modified_after")
    if d is not None and _day(d) is None:
        problems.append("'Modified after' must be a date written like 2026-11-01.")
    flag = (filters or {}).get("new_only")
    if flag is not None and not isinstance(flag, bool):
        problems.append("'New files only' must be on or off.")
    return problems


def _validate_jira(filters: dict | None) -> list[str]:
    problems = []
    for key, values in (filters or {}).items():
        if key not in JIRA_KEYS:
            problems.append(f"Unknown filter '{key}'. Use one of: {', '.join(JIRA_KEYS)}.")
        elif not (isinstance(values, list) and values and all(isinstance(v, str) and v.strip() and len(v) <= JIRA_MAX_LEN for v in values)):
            problems.append(f"The '{key}' filter needs a list of one or more names, like [\"Done\"].")
        elif len(values) > JIRA_MAX_VALUES:
            problems.append(f"The '{key}' filter can name at most {JIRA_MAX_VALUES} values.")
    return problems


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def jira_jql(base_jql: str, flt: dict) -> str:
    """The JQL of the filtered set: ``(<base>) AND status in (...) AND ... ORDER BY ...``. Filters stay structured in the config; this is only
    built for the "about N" count. Values are quoted, never free JQL (MP-45 §4.1)."""
    flt = clean(flt, "jira")
    m = re.search(r"\s+order\s+by\s+.*$", base_jql, flags=re.I | re.S)
    base, order = (base_jql[:m.start()], m.group(0)) if m else (base_jql, "")
    if not flt:
        return base_jql
    field_of = {"status": "status", "status_category": "statusCategory", "priority": "priority"}
    clauses = [f"{field_of[k]} in ({', '.join(_quote(v) for v in flt[k])})" for k in JIRA_KEYS if k in flt]
    return f"({base.strip()}) AND " + " AND ".join(clauses) + order


def _day(value) -> float | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _settled(mtime: float, now: float, minutes: int) -> bool:
    if mtime - now > FUTURE_LIMIT_SECONDS:
        return True
    return now - mtime >= minutes * 60


def apply(scan, filters: dict, ps, now: float) -> None:
    """Turn the entries of a folder scan that a filter does not let through into ``hold`` entries (the scan is changed in place)."""
    filters = clean(filters)
    if not filters or scan.status != "ok":
        return
    since = _day(filters["modified_after"]) if "modified_after" in filters else None
    recorded = {r.source_path: r for r in ps.files.values() if r.source_label == scan.label}
    for entry in scan.entries:
        if entry.status != "candidate":
            continue
        rec = recorded.get(entry.identity)
        code = None
        if since is not None and entry.mtime < since:
            code = KEPT if rec else FILTERED_OUT
        elif "settled_minutes" in filters and not _settled(entry.mtime, now, filters["settled_minutes"]):
            code = WAITING
        elif filters.get("new_only") and rec is not None:
            try:
                changed = content_hash(entry.read_bytes()) != rec.source_hash
            except OSError:
                changed = False          # the planner reports an unreadable file itself
            if changed:
                code = NEW_ONLY
        if code:
            entry.status, entry.reason = "hold", code


def added_of(items) -> int:
    return sum(1 for i in items if i.action == "create")


def summarize(group) -> dict:
    """The preview of one filtered source (a ``GroupPlan``): how many items match, what is added, what the filter holds. Counts only; no names."""
    items = [i for i in group.items if not i.error and i.action in ("create", "update", "rename", "unchanged", "conflict", "hold")]
    held = lambda code: sum(1 for i in items if i.action == "hold" and i.reason == code)      # noqa: E731
    total, out, kept = len(items), held(FILTERED_OUT), held(KEPT)
    waiting, new_only = held(WAITING), held(NEW_ONLY)
    added = sum(1 for i in items if i.action == "create")
    sticky = getattr(group, "sticky", 0)
    matches = total - out - kept - sticky
    zero = total > 0 and matches == 0 and sticky == 0
    if getattr(group, "kind", "") == "jira":
        lines = (["Nothing matches this filter. Nothing will change."] if zero else
                 [f"About {matches} of {total} issues match", f"{added_of(items)} will be added", f"{out} are left out"]
                 + ([f"{sticky} no longer match but stay up to date"] if sticky else []))
        return {"label": group.label, "matches": matches, "of": total, "added": added_of(items), "filtered_out": out, "waiting_to_settle": 0,
                "kept": 0, "new_only_pending": 0, "sticky": sticky, "zero_match": zero, "lines": lines}
    all_waiting = matches > 0 and waiting == matches
    kept_line = [f"{kept} kept: already synced, no longer matches"] if kept else []
    lines = (["Nothing matches this filter. Nothing will change."] + kept_line if zero else
             [f"{matches} of {total} items match"] + ([f"{waiting} waiting to settle"] if waiting else [])
             + [f"{added} will be added", f"{out} are filtered out"] + kept_line
             + (["Everything matching is still settling. Nothing will sync until it stops changing."] if all_waiting else [])
             + ([f"{new_only} changed files not synced: only new files are brought in"] if new_only else []))
    return {"label": group.label, "matches": matches, "of": total, "added": added, "filtered_out": out, "waiting_to_settle": waiting,
            "kept": kept, "new_only_pending": new_only, "zero_match": zero, "all_waiting": all_waiting, "lines": lines}


def _jira_matches(entry, flt: dict) -> bool:
    facts = entry.facts
    return all(str(facts.get(key, "")).lower() in {v.lower() for v in values} for key, values in flt.items())


def apply_jira(scan, flt: dict, ps) -> int:
    """MD-262, sticky (DS-C-1126-1): the filter decides what ENTERS. A listed issue that matches is brought in. One that does not match and was never
    synced is held with no target. One already synced keeps updating, so its file never shows a status that Jira has since changed. Nothing is
    deleted here; an issue missing from the base listing is the scope rule's. Returns how many synced issues stay only because of stickiness."""
    flt = clean(flt, "jira")
    if not flt or scan.status != "ok":
        return 0
    recorded = {r.source_path for r in ps.files.values() if r.source_label == scan.label}
    sticky = 0
    for entry in scan.entries:
        if entry.status != "candidate" or _jira_matches(entry, flt):
            continue
        if entry.identity in recorded:
            sticky += 1
        else:
            entry.status, entry.reason = "hold", FILTERED_OUT
    return sticky
