"""Turns what the app does into content-free usage events (MD-116). The only place that decides what an event says.

Everything here reduces to counts, buckets and fixed enums before it reaches ``usage.emit``, and ``emit`` checks the allowlist again.
Every function is safe to call from any code path: it never raises and never blocks (sending happens in the background).
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone

from . import usage
from .config import DEFAULT_EXCLUDE, DEFAULT_INCLUDE

COUNTED = ("created", "updated", "renamed")          # what a sync changed
FILES = ("created", "updated", "renamed", "unchanged")   # the files a sync is responsible for


def bucket(n: int) -> str:
    """A count as one of the fixed buckets (0, 1-10, 11-100, 101-1000, 1000+)."""
    if n <= 0:
        return "0"
    if n <= 10:
        return "1-10"
    if n <= 100:
        return "11-100"
    if n <= 1000:
        return "101-1000"
    return "1000+"


def trigger_class(trigger: str) -> str:
    """The scheduler is ``schedule``; the CLI, the UI and an agent (MCP) are all someone asking: ``manual``."""
    return "schedule" if trigger == "schedule" else "manual"


def source_type_of(pipeline) -> str:
    """folder, jira, or other for a pipeline that mixes source types."""
    kinds = {"jira" if s.type == "jira" else "folder" if s.type == "folder" else "other" for s in pipeline.sources}
    return kinds.pop() if len(kinds) == 1 else "other"


def auth_mode_props(sources) -> dict:
    """MD-236: ``{"auth_mode": "login" | "public"}`` when Jira is involved, else ``{}``. ``public`` only when every Jira source is read with no login."""
    jira = [s for s in sources if s.type == "jira"]
    if not jira:
        return {}
    return {"auth_mode": "public" if all(s.options.get("auth_mode") == "public" for s in jira) else "login"}


RECIPE_IDS = ("jira-ecosystem-frge", "jira-hibernate-hhh", "jira-sakaiproject-sak")


def recipe_id_of(sources) -> str:
    """MD-238: the built-in recipe a pipeline's sources came from (the marker MD-237 puts on the source), else ``none``.

    Only an id on the fixed list is ever returned: a marker holding anything else (a host, a project, text) is ``none``. Several different recipes
    in one pipeline cannot happen through ``mdpipeline recipe``; if a hand-edited config has them, the first listed is used."""
    for s in sources:
        marker = (s.options or {}).get("recipe_id")
        if marker in RECIPE_IDS:
            return marker
    return "none"


_CLASS_OF_CATEGORY = {"auth": "auth", "vault-locked": "auth", "vault-unsafe": "auth", "rate-limited": "rate_limit", "network": "network",
                      "protected-branch": "target_write", "head-moved": "target_write", "concurrent-change": "target_write",
                      "credential-conflict": "validation",
                      "probe-rejected": "probe_rejected"}          # MD-150: a question WE asked was refused; never what the person typed


def error_class_of(category: str) -> str:
    """A failure category (our own fixed names) as one of the fixed error classes. Anything unknown is ``unknown``: never the message."""
    category = category or ""
    if category.startswith("bad-"):                      # bad-query, bad-jira-site, bad-jira-credential: what the user typed was refused
        return "validation"
    return _CLASS_OF_CATEGORY.get(category, "unknown")


def is_sample_pipeline(pipeline) -> bool:
    """Whether this is the bundled sample (MD-231). Only a flag: a person's own pipeline called "sample" is not it. Never raises."""
    try:
        from . import sample

        return bool(sample.is_sample(pipeline))
    except Exception:                   # noqa: BLE001
        return False


def _error_class_of_result(res) -> str:
    categories = [res.category] + [g.category for g in (res.plan.groups if res.plan else []) if getattr(g, "category", "")]
    for category in categories:
        cls = error_class_of(category)
        if cls != "unknown":
            return cls
    return "unknown"


def _locked(res) -> str | None:
    """The notice kind when the run stopped only because the vault was locked (``vault_locked``) or its file unsafe (``vault_unsafe``): on the
    result itself, or on every source group that failed. ``None`` for any other run."""
    failed = [g for g in (res.plan.groups if res.plan else []) if g.status not in ("ok", "off")]
    categories = {getattr(g, "category", "") for g in failed} if failed else {res.category}
    if categories == {"vault-locked"}:
        return "vault_locked"
    return "vault_unsafe" if categories <= {"vault-locked", "vault-unsafe"} and "vault-unsafe" in categories else None


# --- the sync engine ---------------------------------------------------------------------------------------------------
def sync_finished(res, pipeline) -> None:
    """Called once for every recorded run (never for a dry run). Reports completion, failure, the first file, and the guard."""
    try:
        if res.dry_run:
            return
        kind, counts, is_sample = source_type_of(pipeline), res.counts(), is_sample_pipeline(pipeline)
        mode = {**auth_mode_props(pipeline.sources), "recipe_id": (recipe := recipe_id_of(pipeline.sources))}
        seconds = round(res.duration_ms / 1000, 1)
        if res.result in ("ok", "conflicts"):
            usage.emit("sync_completed", trigger=trigger_class(res.trigger), source_type=kind, **mode,
                       changed_bucket=bucket(sum(counts.get(k, 0) for k in COUNTED)), deleted_bucket=bucket(counts.get("deleted", 0)),
                       duration_s=seconds, is_sample=is_sample)
            files = sum(counts.get(k, 0) for k in FILES)
            store = usage.UsageStore()
            if files > 0 and store.note_first_sync():          # the clock is local and runs even without consent
                usage.emit("first_sync_completed", source_type=kind, **mode, files_bucket=bucket(files), duration_s=seconds,
                           ms_since_first_open=store.ms_since_first_open(), is_sample=is_sample)
            if files > 0 and not is_sample and recipe == "none" and mode.get("auth_mode") != "public" and store.sharing and store.note_first_own_sync():       # MD-231: M1, the first sync of the person's own source; MD-236 AC11: a public site is not (no stamp either)
                usage.emit("first_own_sync_completed", source_type=kind, **mode, files_bucket=bucket(files), duration_s=seconds,
                           ms_since_first_open=store.ms_since_first_open())
            if files > 0 and recipe != "none" and store.sharing and store.note_first_recipe_sync():       # MD-238: Y, a stranger's first recipe sync; never M1
                usage.emit("first_recipe_sync_completed", recipe_id=recipe, files_bucket=bucket(files), duration_s=seconds,
                           ms_since_first_open=store.ms_since_first_open())
            skipped_for_front_matter = len(res.plan.front_matter_warnings) if res.plan else 0
            if skipped_for_front_matter:          # MD-201 AC3: only how many files, never which
                usage.emit("front_matter_warning", files_count=skipped_for_front_matter)
            if getattr(res, "approved", False):
                usage.emit("guard_resolved", cause="unknown", action="approved")
        elif res.result == "error" and _locked(res):
            usage.emit("notice_shown", kind=_locked(res))      # MD-161: waiting for the person to unlock is not a failure; the reliability numbers stay clean
            if res.trigger == "schedule" and _locked(res) == "vault_locked":      # MD-193: but a scheduled run that is still locked after its bounded wait is one we count
                usage.emit("sync_failed", error_class="vault_locked", source_type=kind, **mode, is_sample=is_sample)
        elif res.result == "error":
            usage.emit("sync_failed", error_class=_error_class_of_result(res), source_type=kind, **mode, is_sample=is_sample)
        elif res.result == "blocked":
            usage.emit("guard_triggered", cause="unknown")
            usage.emit("sync_failed", error_class="guard_blocked", source_type=kind, **mode, is_sample=is_sample)
    except Exception:                   # noqa: BLE001 - reporting must never change or fail a sync
        return


def guard_cancelled() -> None:
    try:
        usage.emit("guard_resolved", cause="unknown", action="cancelled")
    except Exception:                   # noqa: BLE001
        return


# --- JQL: only field names, a clause count and whether it sorts ----------------------------------------------------------
_FIELD_ALIASES = {"issuetype": "issuetype", "type": "issuetype", "issue type": "issuetype", "status": "status", "priority": "priority",
                  "updated": "updated", "updateddate": "updated", "created": "created", "createddate": "created", "labels": "labels",
                  "label": "labels", "component": "component", "assignee": "assignee", "project": "project", "sprint": "sprint"}
_TOKEN = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|!=|!~|>=|<=|=|~|>|<|[A-Za-z_][\w.]*|\(|\)|,")
_SYMBOL_OPS = {"=", "!=", "~", "!~", ">", "<", ">=", "<="}
_WORD_OPS = {"in", "not", "is", "was", "changed"}
_KEYWORDS = {"and", "or", "not", "order", "by", "asc", "desc"}


def jql_profile(jql: str) -> dict:
    """Which standard fields a JQL uses, how many clauses it has and whether it has ORDER BY. No value, project key or text survives."""
    text = jql or ""
    uses_order_by = re.search(r"\border\s+by\b", text, re.I) is not None
    main = re.split(r"\border\s+by\b", text, maxsplit=1, flags=re.I)[0]
    tokens = _TOKEN.findall(main)
    fields: set[str] = set()
    clauses = 0
    for i, token in enumerate(tokens[:-1]):
        nxt = tokens[i + 1]
        is_field = token[0] in "\"'" or (re.match(r"[A-Za-z_]", token) and token.lower() not in _KEYWORDS and token.lower() not in _WORD_OPS)
        if is_field and (nxt in _SYMBOL_OPS or nxt.lower() in _WORD_OPS):
            clauses += 1
            name = token.strip("\"'").strip().lower()
            fields.add(_FIELD_ALIASES.get(name, "custom"))
    return {"fields_used": sorted(fields), "clause_count": clauses, "uses_order_by": uses_order_by}


# --- configuration: pipelines, sources, target, scope -----------------------------------------------------------------------
def _kind_of(source) -> str:
    return "jira" if source.type == "jira" else "folder" if source.type == "folder" else "other"


def target_type_of(pipeline) -> str:
    """folder (a directory) or github."""
    return "github" if (pipeline.destination or {}).get("type") == "github" else "folder"


def _destination_key(pipeline) -> tuple:
    d = pipeline.destination or {}
    return (target_type_of(pipeline), d.get("repo", ""), d.get("branch", ""), d.get("path", "") if target_type_of(pipeline) == "folder" else "")


def _emit_jql_scope(source) -> None:
    jql = (source.options or {}).get("jql", "")
    if source.type == "jira" and jql.strip():
        usage.emit("source_scope_edited", source_type="jira", **auth_mode_props([source]), recipe_id=recipe_id_of([source]), kind="jql", **jql_profile(jql))


def _emit_glob_scope(pipeline) -> None:
    if list(pipeline.include) != list(DEFAULT_INCLUDE) or list(pipeline.exclude) != list(DEFAULT_EXCLUDE):
        usage.emit("source_scope_edited", source_type=source_type_of(pipeline), **auth_mode_props(pipeline.sources), recipe_id=recipe_id_of(pipeline.sources), kind="glob",
                   pattern_count=len(pipeline.include) + len(pipeline.exclude))


def _source_added(source, total: int, is_sample: bool) -> None:
    recipe = recipe_id_of([source])
    usage.emit("source_added", source_type=_kind_of(source), **auth_mode_props([source]), recipe_id=recipe, n_sources=total, is_sample=is_sample)
    usage.emit("source_connected", source_type=_kind_of(source), **auth_mode_props([source]), recipe_id=recipe, is_sample=is_sample)
    if recipe == "none":                 # MD-243: a recipe's built-in query is the app's choice, not a person narrowing scope
        _emit_jql_scope(source)


FILTER_TYPE_OF = {"settled_minutes": "settled", "new_only": "new_only", "modified_after": "modified_after",
                  "status": "status", "status_category": "status_category", "priority": "priority"}


def _filter_events(was: dict, now: dict, source_type: str, entry_point: str, preset_used: bool | None = None) -> None:
    """MD-261: a filter turned on or off. The name of the filter from a fixed list and how many are set, never a value; a changed value sends nothing."""
    from .filters import clean

    was, now = clean(was, source_type), clean(now, source_type)
    for key, name in FILTER_TYPE_OF.items():
        if key in now and key not in was:
            usage.emit("filter_added", source_type=source_type, filter_type=name, mode="structured", entry_point=entry_point, n_filters_bucket=bucket(len(now)),
                       **({} if preset_used is None else {"preset_used": preset_used}))
        elif key in was and key not in now:
            usage.emit("filter_removed", source_type=source_type, filter_type=name, mode="structured", entry_point=entry_point, n_filters_bucket=bucket(len(now)))


def _filter_matches_nothing(pipeline, source) -> bool:
    """A saved filter that lets none of the source's files through (a quick scan of the folder; nothing is read into the event)."""
    from .filters import FILTERED_OUT, apply
    from .sources import scan_source
    from .state import PipelineState

    scan = scan_source(source, pipeline.include, pipeline.exclude)
    if scan.status != "ok" or not any(e.status == "candidate" for e in scan.entries):
        return False
    apply(scan, source.filters, PipelineState(), time.time())
    left = [e for e in scan.entries if e.status in ("candidate", "hold")]
    return bool(left) and all(e.status == "hold" and e.reason == FILTERED_OUT for e in left)


def _filters_saved(old, new, entry_point: str) -> None:
    before = {s.label: s for s in old.sources} if old is not None else {}
    for source in new.sources:
        if source.type not in ("folder", "jira") or not source.filters:
            if before.get(source.label) is not None and before[source.label].filters:
                _filter_events(before[source.label].filters, {}, before[source.label].type, entry_point)
            continue
        was = before.get(source.label)
        _filter_events(was.filters if was is not None else {}, source.filters, source.type, entry_point, getattr(source, "preset_used", None))
        if source.type == "jira":                # a Jira source's zero-match is known from the preview, not from a local scan
            continue
        if (was.filters if was is not None else {}) != source.filters and _filter_matches_nothing(new, source):
            usage.emit("filter_saved_zero_match", source_type="folder")


def filter_preview_viewed(res) -> None:
    """A dry run of a pipeline with filters was shown: for each filtered source, how many items match and how many are kept out, as buckets."""
    try:
        if not (res.dry_run and res.plan):
            return
        from .filters import summarize

        for group in res.plan.groups:
            if group.filtered:
                s = summarize(group)
                usage.emit("filter_preview_viewed", source_type=group.kind or "folder", matches_bucket=bucket(s["matches"]),
                           held_bucket=bucket(s["filtered_out"] + s["kept"] + s["waiting_to_settle"] + s["new_only_pending"]))
    except Exception:                   # noqa: BLE001
        return


def pipeline_created(n_pipelines: int, pipeline) -> None:
    """A pipeline was saved (CLI or UI): the pipeline, each of its sources, its target and any narrowed scope."""
    try:
        is_sample = is_sample_pipeline(pipeline)
        usage.emit("pipeline_created", n_pipelines=n_pipelines, recipe_id=recipe_id_of(pipeline.sources), is_sample=is_sample)
        for source in pipeline.sources:
            _source_added(source, len(pipeline.sources), is_sample)
        usage.emit("target_connected", target_type=target_type_of(pipeline))
        _emit_glob_scope(pipeline)
        _filters_saved(None, pipeline, "first_setup")
    except Exception:                   # noqa: BLE001
        return


def pipeline_removed(pipeline) -> None:
    """A whole pipeline was removed in the UI (MD-134): the existing ``source_removed`` event, once per source. Never which one."""
    try:
        for _ in pipeline.sources:
            usage.emit("source_removed")
    except Exception:                   # noqa: BLE001
        return


def pipeline_updated(old, new) -> None:
    """A pipeline was edited: what was added, removed, switched on/off, re-scoped or re-targeted. Nothing for an edit that changes none of these."""
    try:
        before = {s.label: s for s in old.sources}
        for source in new.sources:
            was = before.get(source.label)
            if was is None:
                _source_added(source, len(new.sources), is_sample_pipeline(new))
                continue
            if was.enabled != source.enabled:
                usage.emit("source_toggled", state="on" if source.enabled else "off")
            if source.type == "jira" and (was.options or {}).get("jql", "") != (source.options or {}).get("jql", ""):
                _emit_jql_scope(source)
        for label in before:
            if label not in {s.label for s in new.sources}:
                usage.emit("source_removed")                 # which one, and for how long, is not recorded
        if _destination_key(old) != _destination_key(new):
            usage.emit("target_connected", target_type=target_type_of(new))
        if (list(old.include), list(old.exclude)) != (list(new.include), list(new.exclude)):
            _emit_glob_scope(new)
        if old.schedule != new.schedule:
            schedule_changed(old.schedule, new.schedule)
        _filters_saved(old, new, "later")
    except Exception:                   # noqa: BLE001
        return


def schedule_changed(old_interval: str, new_interval: str) -> None:
    """A pipeline's scheduled-sync interval changed (MD-121). Only the two fixed interval buckets, never the pipeline."""
    try:
        usage.emit("schedule_changed", old_interval=old_interval, new_interval=new_interval)
    except Exception:                   # noqa: BLE001
        return


def background_started(how: str) -> None:
    """The background process holds its lock and starts ticking (MD-165). How it was started, and (MD-168) whether a desktop session exists and
    whether lingering is on: fixed yes/no/unknown words, read only."""
    try:
        from . import autostart

        usage.emit("background_started", how=how, desktop_session=autostart.desktop_state(), linger_enabled=autostart.linger_state())
    except Exception:                   # noqa: BLE001
        return


def background_self_healed(what: str, via: str) -> None:
    """MD-212 (H-BOOT-2): background sync was found dead and put back. ``what`` is the login item or the process; ``via`` the door (cli / app / mcp)."""
    try:
        usage.emit("background_self_healed", what=what, via=via)
    except Exception:                   # noqa: BLE001
        return


def background_not_running_shown(surface: str) -> bool:
    """MD-212 (H-BOOT-2): the "background sync isn't running" notice is on screen. Counted ONCE per outage, however many screens and commands show it;
    the next heartbeat (``background.record_heartbeat``) ends the outage. Returns whether it was reported."""
    try:
        from .schedulestore import SchedulerStore

        with SchedulerStore().update() as data:
            if data["background"].get("not_running_shown"):
                return False
            data["background"]["not_running_shown"] = True
        return usage.emit("notice_shown", kind="background_not_running", surface=surface)
    except Exception:                   # noqa: BLE001
        return False


def background_not_running_acted(via: str) -> None:
    """MD-212: the person used the 'Start sync again' action (via app) or the restart command (via cli) while the notice was up."""
    try:
        usage.emit("notice_acted", kind="background_not_running", via=via)
    except Exception:                   # noqa: BLE001
        return


def linger_notice_shown(surface: str, now: datetime | None = None) -> bool:
    """MD-168 (H-LINGER-1): the linger line was on screen at ``surface`` (ready / home / settings / cli). Reported once per screen per UTC day,
    however often the screen redraws. Returns whether it was reported."""
    try:
        day = (now or datetime.now(timezone.utc)).date().isoformat()
        if not usage.UsageStore().claim_daily(f"linger_notice_{surface}", day):
            return False
        return usage.emit("notice_shown", kind="linger", surface=surface)
    except Exception:                   # noqa: BLE001
        return False


def linger_notice_hidden(surface: str = "home") -> None:
    """MD-168: the person pressed Hide on the linger line. A fixed kind and the screen."""
    try:
        usage.emit("notice_hidden", kind="linger", surface=surface)
    except Exception:                   # noqa: BLE001
        return


# --- opening the app, the credential check ------------------------------------------------------------------------------------
def app_opened(*, first_only: bool = False) -> None:
    """The app was opened (the UI server served its page, or a CLI run). Starts the time-to-value clock the first time, even without
    consent; also reports an update once, with the previous version only. ``first_only``: a CLI run is not an "open" unless it is the
    very first use (the UI reports every launch)."""
    try:
        store = usage.UsageStore()
        first = store.touch_first_open()
        previous = store.swap_version(usage.__version__)
        if first or not first_only:
            usage.emit("app_opened", first_open=first)
        if previous:
            _refresh_login_item()               # MD-171: after an update, an old login item is rewritten (with or without usage consent)
            from .install_info import install_method

            usage.emit("app_updated", previous_version=previous, install_method=install_method(), **store.take_download(usage.__version__))
    except Exception:                   # noqa: BLE001
        return


def _refresh_login_item() -> None:
    try:
        from . import scheduler

        scheduler.refresh_login_item()
    except Exception:                   # noqa: BLE001 - housekeeping must never break opening the app
        return


def jira_checked(ok: bool, category: str = "", public: bool = False) -> None:
    """The user tested a Jira connection (UI or CLI): started, then completed or failed (a class, never the message)."""
    try:
        mode = {"auth_mode": "public" if public else "login"}
        usage.emit("source_auth_started", source_type="jira", auth_method="token", **mode)
        if ok:
            usage.emit("source_auth_completed", source_type="jira", auth_method="token", **mode)
        else:
            usage.emit("source_auth_failed", source_type="jira", auth_method="token", error_class=error_class_of(category), **mode)
    except Exception:                   # noqa: BLE001
        return


def jira_project_picked(method: str, count: int) -> None:
    """The person chose Jira projects with the picker, or wrote their own JQL (MD-141): a method and a count bucket, nothing else."""
    try:
        usage.emit("jira_project_pick", method=method, count_bucket=bucket(count))
    except Exception:                   # noqa: BLE001
        return


def dry_run_viewed(res) -> None:
    """A dry run was shown (``sync --dry-run``): how many items and how many would be deleted, as buckets."""
    try:
        if not (res.dry_run and res.plan):
            return
        counts = res.counts()
        items = sum(n for key, n in counts.items() if key not in ("errors", "skipped"))
        usage.emit("dry_run_viewed", items_bucket=bucket(items), would_delete_bucket=bucket(counts.get("deleted", 0)))
    except Exception:                   # noqa: BLE001
        return
