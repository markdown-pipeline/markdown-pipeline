# Usage events (MD-116, FR-S2)

Generated from `src/mdpipeline/usage_events.py` by `scripts/gen_usage_events_doc.py`. Do not edit by hand: a test fails when this file
differs from the allowlist. For marketing's PostHog funnels (MM-91).

## Rules

- **Consent first.** Nothing is queued or sent unless the user chose "Share usage" (MD-115). Declining, or not choosing, sends nothing.
- **Allowlist.** Only the events and properties below can be sent. Anything else is dropped before it is queued, and a value that is not
  one of the allowed values is dropped too. There is no free-text property on any automatic event. The only words that can leave are the ones
  a person types in a source request or a feedback answer and sends with the Send button (see the two explicit sends below).
- **Never sent:** titles, file or folder names, paths, JQL or any query text, project keys, URLs, site names, repository names, emails,
  tokens, error text.
- **Allowed:** fixed lists we define, whole-number counts, durations, booleans and the random IDs below.

## Transport

Events are queued locally, then sent in batches of 20 to PostHog's US cloud (`https://us.i.posthog.com/batch/`, https only, only that
host) from a background thread or a detached process, so a sync, the UI, the CLI and the MCP server never wait for the network. A failed
batch stays queued; each event carries a unique `uuid`, so a resent duplicate is dropped by the analytics host. The last 50 events sent
are shown exactly as sent in Settings → Privacy & usage and by `mdpipeline usage log`.

## What every event carries

| Property | Meaning |
|---|---|
| `distinct_id` | the random `install_id` (reset any time in Settings or with `mdpipeline usage reset-id`): the only identifier |
| `app_version` | the running version |
| `deployment` | always `local` for this app |
| `session_id` | random, new at each launch, never stored across launches |
| `is_internal` | `true` only for the developers' own installs and test runs, `false` for everyone else. It is a yes/no and says nothing about you. It is set by running with `MDPIPELINE_INTERNAL=1` (kept afterwards; `MDPIPELINE_INTERNAL=0` takes it off) |
| `$process_person_profile` | always `false`: tells PostHog not to build a person profile |
| `$geoip_disable` | always `true`: tells PostHog not to work out a country or city (MD-232) |
| `timestamp` | when the event happened (an `agent_read` day count is dated to that day) |
| `uuid` | unique per event |

## `auth_mode` on events that carry `source_type`

For a Jira source, these events also carry `auth_mode`: `login` (your Atlassian email and API token) or `public` (a public Jira Cloud site read
with no login). It is one of those two words and never a site name or address. Folder-only pipelines send no `auth_mode`. If a pipeline has more than one Jira source, it is `public` only when every one of them is read with no login.

## Not events of this list

- **`consent_outcome`** (`share` / `decline`, never `no_answer`): the one-time count of an install's first answer, sent only by a usage store
  created by 0.1.24 or later. Its `distinct_id` is the fixed word `anonymous-counter`, not the install ID. Its properties are `outcome` and
  `is_internal` (plus `$process_person_profile: false` and `$geoip_disable: true`): no install ID, app version, session ID or time. It is shown in the
  live log, labelled "one-time count, no install ID", and is never queued with the events above.
- **Filter events** (`filter_*`) ship with the filter UI. **`teammate_added`** ships with team features. Neither is allowed yet.

## A. Activation path and friction (time to value)

### `app_opened`

Start of the time-to-value clock. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `first_open` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "app_opened",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "first_open": true,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `consent_decided`

Consent rate (only a 'share' can be sent: a decline sends nothing, it is only counted by the opt-in counter). Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `choice` | `share` |

Example payload as sent:

```json
{
  "event": "consent_decided",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "choice": "share",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `onboarding_step_viewed`

Where people stop (the key funnel). Emitted from: ui.

| Property | Allowed values |
|---|---|
| `step` | `consent` / `choose_source` / `authorize` / `choose_scope` / `choose_target` / `preview` / `first_sync` / `connect_agent` |

Example payload as sent:

```json
{
  "event": "onboarding_step_viewed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "step": "choose_source",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `onboarding_step_completed`

Where people stop (the key funnel); on the where-files-go step also whether the first run writes to a folder or a GitHub repo, and whether the suggested folder was edited (MD-152, MD-159, H-TGT-1, H-DEST-1). Emitted from: ui.

| Property | Allowed values |
|---|---|
| `step` | `consent` / `choose_source` / `authorize` / `choose_scope` / `choose_target` / `preview` / `first_sync` / `connect_agent` |
| `ms_on_step` | whole number, 0 to 3,000,000,000 |
| `target` | `directory` / `github` |
| `dest_changed` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "onboarding_step_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "step": "choose_target",
    "ms_on_step": 21000,
    "target": "directory",
    "dest_changed": false,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_add_started`

Which source people reach for first. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `entry_point` | `empty_state` / `editor` / `onboarding` / `home` / `activity` / `view` / `settings` / `other` |

Example payload as sent:

```json
{
  "event": "source_add_started",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "entry_point": "empty_state",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_auth_started`

Credential friction. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `auth_method` | `token` / `oauth` |

Example payload as sent:

```json
{
  "event": "source_auth_started",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "auth_method": "token",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_auth_completed`

Credential friction. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `auth_method` | `token` / `oauth` |

Example payload as sent:

```json
{
  "event": "source_auth_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "auth_method": "token",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_auth_failed`

Credential friction. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `auth_method` | `token` / `oauth` |
| `error_class` | `auth` / `rate_limit` / `network` / `guard_blocked` / `target_write` / `validation` / `probe_rejected` / `script_missing` / `vault_locked` / `unknown` |

Example payload as sent:

```json
{
  "event": "source_auth_failed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "auth_method": "token",
    "error_class": "auth",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_connected`

R4: a source is connected. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `is_sample` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "source_connected",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "recipe_id": "none",
    "is_sample": false,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `target_connected`

Destination preference. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `target_type` | `folder` / `github` |

Example payload as sent:

```json
{
  "event": "target_connected",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "target_type": "github",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `dry_run_viewed`

Use of the trust preview. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `items_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `would_delete_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |

Example payload as sent:

```json
{
  "event": "dry_run_viewed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "items_bucket": "11-100",
    "would_delete_bucket": "0",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `first_sync_completed`

Time to first file. Emitted from: engine.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `files_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `duration_s` | seconds, 0 to 1,000,000, one decimal |
| `ms_since_first_open` | whole number, 0 to 3,000,000,000 |
| `is_sample` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "first_sync_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "recipe_id": "none",
    "files_bucket": "11-100",
    "duration_s": 12.4,
    "ms_since_first_open": 241000,
    "is_sample": false,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `first_own_sync_completed`

MD-231, M1: the first sync of the person's own source (not the bundled sample) that wrote files. Emitted from: engine. It is not sent for a sync that reads a public Jira site with no login (auth_mode `public`). The first later sync of your own source then counts instead.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` |
| `files_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `duration_s` | seconds, 0 to 1,000,000, one decimal |
| `ms_since_first_open` | whole number, 0 to 3,000,000,000 |

Example payload as sent:

```json
{
  "event": "first_own_sync_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "files_bucket": "11-100",
    "duration_s": 12.4,
    "ms_since_first_open": 241000,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `first_recipe_sync_completed`

MD-238, EXP-1112-RC1 Y: a stranger's first sync of a built-in recipe that wrote files (never counted as first_own_sync_completed). Emitted from: engine. `recipe_id` says which built-in example you ran (a fixed list), never your sites or queries. Sent once per install.

| Property | Allowed values |
|---|---|
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `files_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `duration_s` | seconds, 0 to 1,000,000, one decimal |
| `ms_since_first_open` | whole number, 0 to 3,000,000,000 |

Example payload as sent:

```json
{
  "event": "first_recipe_sync_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "recipe_id": "jira-hibernate-hhh",
    "files_bucket": "101-1000",
    "duration_s": 55.5,
    "ms_since_first_open": 61000,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `error_shown`

Friction hotspots; the page's own scripts: ui_area `page`, error_class `script_missing` and which script did not load (MD-217, H-SCRIPT-1: does it happen to outside users). Emitted from: ui.

| Property | Allowed values |
|---|---|
| `ui_area` | `home` / `editor` / `source` / `target` / `preview` / `activity` / `view` / `settings` / `onboarding` / `page` / `other` |
| `error_class` | `auth` / `rate_limit` / `network` / `guard_blocked` / `target_write` / `validation` / `probe_rejected` / `script_missing` / `vault_locked` / `unknown` |
| `script` | `browse` / `firstrun` / `other` |

Example payload as sent:

```json
{
  "event": "error_shown",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "ui_area": "page",
    "error_class": "script_missing",
    "script": "firstrun",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `help_opened`

Where users get confused. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `topic_id` | `jira_token` / `github_signin` / `big_change_guard` / `target` / `agent_connect` / `other` |

Example payload as sent:

```json
{
  "event": "help_opened",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "topic_id": "jira_token",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `session_ended_before_first_sync`

Abandonment point. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `last_step` | `consent` / `choose_source` / `authorize` / `choose_scope` / `choose_target` / `preview` / `first_sync` / `connect_agent` |

Example payload as sent:

```json
{
  "event": "session_ended_before_first_sync",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "last_step": "authorize",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `secret_store_used`

Which store keeps the person's secrets: the OS keychain or the user-only file when there is none (MD-163, H-KEY-1: the share of users without a keychain); no content. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `store` | `keychain` / `file` |

Example payload as sent:

```json
{
  "event": "secret_store_used",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "store": "file",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```


## B. Value and habit

### `agent_snippet_copied`

The aha step was taken. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `agent` | `claude_code` / `codex` / `cursor` / `other` |

Example payload as sent:

```json
{
  "event": "agent_snippet_copied",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "agent": "claude_code",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `agent_read`

R4+ aha and R5 habit: reads through MCP per day (a count, nothing else). Emitted from: mcp.

| Property | Allowed values |
|---|---|
| `reads_count` | whole number, 0 to 1,000,000 |

Example payload as sent:

```json
{
  "event": "agent_read",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "reads_count": 7,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `first_agent_read`

Did the agent ever read the files, and how long after the first sync. Emitted from: mcp.

| Property | Allowed values |
|---|---|
| `ms_since_first_sync` | whole number, 0 to 3,000,000,000 |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `mixed` / `none` |

Example payload as sent:

```json
{
  "event": "first_agent_read",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "ms_since_first_sync": 340000,
    "recipe_id": "none",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `sync_completed`

'Always current' works. Emitted from: engine.

| Property | Allowed values |
|---|---|
| `trigger` | `schedule` / `manual` |
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `changed_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `deleted_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `duration_s` | seconds, 0 to 1,000,000, one decimal |
| `is_sample` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "sync_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "trigger": "manual",
    "source_type": "jira",
    "auth_mode": "login",
    "recipe_id": "none",
    "changed_bucket": "1-10",
    "deleted_bucket": "0",
    "duration_s": 3.2,
    "is_sample": false,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `sync_failed`

Reliability as users see it. Emitted from: engine.

| Property | Allowed values |
|---|---|
| `error_class` | `auth` / `rate_limit` / `network` / `guard_blocked` / `target_write` / `validation` / `probe_rejected` / `script_missing` / `vault_locked` / `unknown` |
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `is_sample` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "sync_failed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "error_class": "network",
    "source_type": "jira",
    "auth_mode": "login",
    "recipe_id": "none",
    "is_sample": false,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `front_matter_warning`

H-FM-3: how common invalid hand-written front matter is in real folders (MD-201: a count of files, no path, no name, no line). Emitted from: engine.

| Property | Allowed values |
|---|---|
| `files_count` | whole number, 0 to 1,000 |

Example payload as sent:

```json
{
  "event": "front_matter_warning",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "files_count": 1,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `guard_triggered`

Big-change friction. Emitted from: engine.

| Property | Allowed values |
|---|---|
| `cause` | `filter_change` / `scope_change` / `source_change` / `unknown` |

Example payload as sent:

```json
{
  "event": "guard_triggered",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "cause": "unknown",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `guard_resolved`

Big-change friction. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `cause` | `filter_change` / `scope_change` / `source_change` / `unknown` |
| `action` | `approved` / `cancelled` |

Example payload as sent:

```json
{
  "event": "guard_resolved",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "cause": "unknown",
    "action": "approved",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `view_mode_opened`

Do users check state. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `entry_point` | `empty_state` / `editor` / `onboarding` / `home` / `activity` / `view` / `settings` / `other` |

Example payload as sent:

```json
{
  "event": "view_mode_opened",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "entry_point": "home",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `activity_viewed`

Do users check state. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `entry_point` | `empty_state` / `editor` / `onboarding` / `home` / `activity` / `view` / `settings` / `other` |

Example payload as sent:

```json
{
  "event": "activity_viewed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "entry_point": "home",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `item_reason_viewed`

'Why is my file missing?' volume. Emitted from: ui.

Not emitted yet: ships with MD-122.

| Property | Allowed values |
|---|---|
| `reason` | `filtered` / `waiting_to_settle` / `deleted_in_source` |

Example payload as sent:

```json
{
  "event": "item_reason_viewed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "reason": "deleted_in_source",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```


## C. Expansion

### `source_added`

Expansion. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `n_sources` | whole number, 0 to 1,000 |
| `is_sample` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "source_added",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "recipe_id": "none",
    "n_sources": 2,
    "is_sample": false,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_toggled`

Expansion. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `state` | `on` / `off` |

Example payload as sent:

```json
{
  "event": "source_toggled",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "state": "off",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_removed`

Expansion. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `age_bucket` | `<1h` / `<1d` / `<7d` / `>=7d` |

Example payload as sent:

```json
{
  "event": "source_removed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "age_bucket": "<7d",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `pipeline_created`

Expansion. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `n_pipelines` | whole number, 0 to 1,000 |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `is_sample` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "pipeline_created",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "n_pipelines": 1,
    "recipe_id": "none",
    "is_sample": false,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```


## D. Intent

### `source_scope_edited`

Do users narrow scope today? (cheapest demand evidence). Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `recipe_id` | `jira-ecosystem-frge` / `jira-hibernate-hhh` / `jira-sakaiproject-sak` / `none` |
| `kind` | `jql` / `glob` / `project` |
| `fields_used` | list of: `status` / `priority` / `issuetype` / `updated` / `created` / `labels` / `component` / `assignee` / `project` / `sprint` / `custom` |
| `clause_count` | whole number, 0 to 1,000 |
| `pattern_count` | whole number, 0 to 1,000 |
| `uses_order_by` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "source_scope_edited",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "jira",
    "auth_mode": "login",
    "recipe_id": "none",
    "kind": "jql",
    "fields_used": [
      "status",
      "updated"
    ],
    "clause_count": 2,
    "pattern_count": 0,
    "uses_order_by": true,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `filter_added`

MD-261, LQ-SF-1/2/3: do users narrow a source, with which kind of filter, and in first setup or later? Never a value, path, date or minute count. Emitted from: ui, cli. `n_filters_bucket` is how many filters the source has after the change, as a bucket. `preset_used` (MD-263, LQ-SF-2) is only sent by the app's editor: the filters started from a preset (yes) or from the pickers (no).

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `filter_type` | `settled` / `new_only` / `modified_after` / `status` / `status_category` / `priority` |
| `mode` | `structured` / `advanced` |
| `entry_point` | `first_setup` / `later` |
| `n_filters_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `preset_used` | `true` / `false` |

Example payload as sent:

```json
{
  "event": "filter_added",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "folder",
    "auth_mode": "login",
    "filter_type": "settled",
    "mode": "structured",
    "entry_point": "later",
    "n_filters_bucket": "1-10",
    "preset_used": true,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `filter_removed`

MD-261, LQ-SF-4: how soon and how often a filter is taken off again (the trust guardrail). Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `filter_type` | `settled` / `new_only` / `modified_after` / `status` / `status_category` / `priority` |
| `mode` | `structured` / `advanced` |
| `entry_point` | `first_setup` / `later` |
| `n_filters_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |

Example payload as sent:

```json
{
  "event": "filter_removed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "folder",
    "auth_mode": "login",
    "filter_type": "settled",
    "mode": "structured",
    "entry_point": "later",
    "n_filters_bucket": "0",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `filter_preview_viewed`

MD-261, D-SF-8: is the preview of a filter looked at before saving? Buckets only, never names. Emitted from: ui, cli. `held_bucket` counts the files the filter keeps out or keeps as they are.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |
| `matches_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |
| `held_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |

Example payload as sent:

```json
{
  "event": "filter_preview_viewed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "folder",
    "auth_mode": "login",
    "matches_bucket": "11-100",
    "held_bucket": "1-10",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `filter_saved_zero_match`

MD-261, LQ-SF-4: how often a filter that matches nothing is saved (is the preview understood?). Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `source_type` | `folder` / `jira` / `other` |
| `auth_mode` | `login` / `public` |

Example payload as sent:

```json
{
  "event": "filter_saved_zero_match",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_type": "folder",
    "auth_mode": "login",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `jira_project_pick`

Does the project picker cut the Jira step? (MD-141: method and a bucket, never a key, name or query). Emitted from: ui.

| Property | Allowed values |
|---|---|
| `method` | `picker` / `advanced_jql` |
| `count_bucket` | `0` / `1-10` / `11-100` / `101-1000` / `1000+` |

Example payload as sent:

```json
{
  "event": "jira_project_pick",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "method": "picker",
    "count_bucket": "1-10",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `folder_pick`

Do people browse for a folder or type it? (MD-142: a method, never a path or folder name). Emitted from: ui.

| Property | Allowed values |
|---|---|
| `method` | `browse` / `typed` / `recent` |

Example payload as sent:

```json
{
  "event": "folder_pick",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "method": "browse",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `branch_pick`

Do people choose a GitHub branch from the list or type it? (MD-143: a method, never a branch name). Emitted from: ui.

| Property | Allowed values |
|---|---|
| `method` | `picker` / `typed` |

Example payload as sent:

```json
{
  "event": "branch_pick",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "method": "picker",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```


## E. Product additions (install, agent, schedule, requests, notices)

### `install_completed`

Install funnel; when the install script downloaded a release asset, which one (MD-205: release downloads we can tell from other people's, with is_internal). Emitted from: cli.

| Property | Allowed values |
|---|---|
| `os` | `macos` / `linux` / `windows` / `other` |
| `install_method` | `script` / `pip` / `pipx` / `uv` / `uvx` / `registry` / `source` / `other` |
| `release_version` | a release number such as `0.3.1` |
| `asset_name` | the file name of our release wheel, such as `mdpipeline-0.3.1-py3-none-any.whl` (nothing else is accepted) |
| `download_source` | `github_release` |

Example payload as sent:

```json
{
  "event": "install_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "os": "macos",
    "install_method": "script",
    "release_version": "0.1.16",
    "asset_name": "mdpipeline-0.1.16-py3-none-any.whl",
    "download_source": "github_release",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `agent_connected`

The aha step: the agent is connected. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `agent` | `claude_code` / `codex` / `cursor` / `other` |
| `method` | `auto` / `manual` |

Example payload as sent:

```json
{
  "event": "agent_connected",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "agent": "claude_code",
    "method": "auto",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `try_started`

Taste with sample data. Emitted from: ui, cli.

No properties.

Example payload as sent:

```json
{
  "event": "try_started",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `try_completed`

Taste with sample data. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `duration_s` | seconds, 0 to 1,000,000, one decimal |

Example payload as sent:

```json
{
  "event": "try_completed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "duration_s": 4.5,
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `schedule_changed`

Is scheduled sync kept on. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `old_interval` | `off` / `15m` / `1h` / `6h` / `daily` |
| `new_interval` | `off` / `15m` / `1h` / `6h` / `daily` |

Example payload as sent:

```json
{
  "event": "schedule_changed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "old_interval": "1h",
    "new_interval": "daily",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `source_requested`

Source demand (an explicit send: goes out even with sharing off). Emitted from: ui.

**An explicit send:** it goes out even when sharing is off, only when the user presses Send, and the live log labels it "goes to the team".

| Property | Allowed values |
|---|---|
| `source_id` | `confluence` / `notion` / `google_drive` / `github_issues` / `linear` / `slack` / `sharepoint` / `jira_data_center` / `other` |
| `other_source` | words the person typed and pressed Send on, up to 100 characters (explicit sends only; labelled "goes to the team") |
| `email` | an e-mail address the person typed next to "Email me if we add it" and pressed Send on (optional; explicit sends only) |

Example payload as sent:

```json
{
  "event": "source_requested",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "source_id": "other",
    "other_source": "Linear",
    "email": "dana@acme.dev",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `feedback_answered`

The why behind drop-offs (an explicit send). Emitted from: ui.

**An explicit send:** it goes out even when sharing is off, only when the user presses Send, and the live log labels it "goes to the team".

| Property | Allowed values |
|---|---|
| `question_id` | `first_sync_expectation` / `no_agent_read_3d` / `last_source_removed` / `stopped_before_first_sync` |
| `answer` | `yes` / `partly` / `no` / `other` / `no_agent_installed` / `dont_know_how` / `tried_failed` / `no_time` / `files_not_useful` / `just_testing` / `wrong_source` / `not_useful` / `privacy_worry` / `broke` / `reads_folder_directly` / `sign_in_trouble` / `step_unclear` / `source_missing` / `just_looking` |
| `comment` | words the person typed and pressed Send on, up to 500 characters (explicit sends only; labelled "goes to the team") |

Example payload as sent:

```json
{
  "event": "feedback_answered",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "question_id": "first_sync_expectation",
    "answer": "partly",
    "comment": "Missing the comments",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `feedback_shown`

How many times each one-question card was shown, so the answer rate can be read (MD-172): only which question, never its text. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `question_id` | `first_sync_expectation` / `no_agent_read_3d` / `last_source_removed` / `stopped_before_first_sync` |

Example payload as sent:

```json
{
  "event": "feedback_shown",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "question_id": "first_sync_expectation",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `notice_shown`

Reliability notices users get; for the headless-Linux linger line (kind `linger`, MD-168, H-LINGER-1) also the screen it was shown on, at most once per screen per day; kind `setup_mode` (MD-196): an agent started the MCP server before any output folder was set up, at most once per server start. Emitted from: ui, engine, cli, mcp.

| Property | Allowed values |
|---|---|
| `kind` | `sync_failed` / `source_missing` / `stale` / `guard_blocked` / `vault_locked` / `vault_unsafe` / `linger` / `setup_mode` / `background_not_running` |
| `surface` | `ready` / `home` / `settings` / `cli` |

Example payload as sent:

```json
{
  "event": "notice_shown",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "kind": "linger",
    "surface": "home",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `notice_hidden`

The person pressed Hide on the linger line on Home (MD-168, H-LINGER-1); a fixed kind and screen, nothing else. Emitted from: ui.

| Property | Allowed values |
|---|---|
| `kind` | `linger` |
| `surface` | `ready` / `home` / `settings` / `cli` |

Example payload as sent:

```json
{
  "event": "notice_hidden",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "kind": "linger",
    "surface": "home",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `update_notice_shown`

Do releases reach people (MD-222, H-UPD-2): a newer version was shown, with the two version numbers and where (command line or app page), at most once a day per place. Emitted from: cli, ui.

| Property | Allowed values |
|---|---|
| `from_version` | a release number such as `0.3.1` |
| `to_version` | a release number such as `0.3.1` |
| `surface` | `cli` / `app` |

Example payload as sent:

```json
{
  "event": "update_notice_shown",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "from_version": "0.1.17",
    "to_version": "0.1.19",
    "surface": "cli",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `update_notice_acted`

Do releases reach people (MD-222, H-UPD-2): the first run on the version a notice named, with the two version numbers. Emitted from: cli, ui.

| Property | Allowed values |
|---|---|
| `from_version` | a release number such as `0.3.1` |
| `to_version` | a release number such as `0.3.1` |

Example payload as sent:

```json
{
  "event": "update_notice_acted",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "from_version": "0.1.17",
    "to_version": "0.1.19",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `notice_acted`

The person acted on a notice: used 'Start sync again' in the app or ran the restart command while the 'background sync isn't running' notice was up (MD-212, H-BOOT-2: shown -> acted -> cleared); a fixed kind and door, nothing else. Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `kind` | `background_not_running` |
| `via` | `app` / `cli` |

Example payload as sent:

```json
{
  "event": "notice_acted",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "kind": "background_not_running",
    "via": "app",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `app_updated`

Update adoption; when `update` (a script install) downloaded a release asset, which one (MD-205). Emitted from: ui, cli.

| Property | Allowed values |
|---|---|
| `previous_version` | a release number such as `0.3.1` |
| `install_method` | `script` / `pip` / `pipx` / `uv` / `uvx` / `registry` / `source` / `other` |
| `release_version` | a release number such as `0.3.1` |
| `asset_name` | the file name of our release wheel, such as `mdpipeline-0.3.1-py3-none-any.whl` (nothing else is accepted) |
| `download_source` | `github_release` |

Example payload as sent:

```json
{
  "event": "app_updated",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "previous_version": "0.3.1",
    "install_method": "script",
    "release_version": "0.3.2",
    "asset_name": "mdpipeline-0.3.2-py3-none-any.whl",
    "download_source": "github_release",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `background_started`

How the background process got started: the login item, the systemd user service, the app's own restart, or by hand (MD-165, H-HEADLESS-1: how many installs have no desktop login); whether a desktop session exists and whether systemd lingering is on (MD-168, yes/no/unknown, read only); no content. Emitted from: cli.

| Property | Allowed values |
|---|---|
| `how` | `login_item` / `user_service` / `app_start` / `manual` |
| `desktop_session` | `yes` / `no` / `unknown` |
| `linger_enabled` | `yes` / `no` / `unknown` |

Example payload as sent:

```json
{
  "event": "background_started",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "how": "user_service",
    "desktop_session": "no",
    "linger_enabled": "no",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```

### `background_self_healed`

How often background sync was found dead and put back (MD-212, H-BOOT-2): the login item re-created, or the process started again by a command, the app or an agent's mcp session; no paths, no names. Emitted from: cli.

| Property | Allowed values |
|---|---|
| `what` | `login_item` / `process` |
| `via` | `cli` / `app` / `mcp` |

Example payload as sent:

```json
{
  "event": "background_self_healed",
  "distinct_id": "7f3c1a52-0d4e-4b8a-9c21-5e6f0a1b2c3d",
  "uuid": "0b9c6f1e-2a47-4d35-8f10-6c7e9d2a4b58",
  "timestamp": "2026-10-08T09:15:02Z",
  "properties": {
    "what": "login_item",
    "via": "cli",
    "app_version": "1.2.3",
    "deployment": "local",
    "session_id": "9e1d4c7a2b6f4e8d8a3c5b7f1e2d4a6c",
    "is_internal": false,
    "$process_person_profile": false,
    "$geoip_disable": true
  }
}
```
