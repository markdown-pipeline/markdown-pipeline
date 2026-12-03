# What we send

Markdown Pipeline can send anonymous usage data so we can see where setup is hard. **It is off until you choose.**

When you first answer the usage question, the app sends **one anonymous count of your answer**: "share" or "don't share", plus a yes/no that is "no" for you (it marks our own test computers). Nothing else (details below). If you choose "Don't share", that count is the only thing ever sent. If you never answer, nothing is sent. You can change your mind any time in **Settings → Privacy & usage**, or with `mdpipeline usage on` and `mdpipeline usage off`. Changing your mind later sends nothing new.

Your files, and what is in them, never leave your computer through this. Markdown Pipeline only reads your sources (it never changes them) and
writes Markdown files to a folder on your computer, or to a GitHub repo you choose. The folder browser (the **Browse** button) lists only folder names on your computer, to your
screen; nothing it shows is sent anywhere.

## What is never sent

Titles, file or folder names, paths, search or JQL text, project keys, URLs, site names, repository names, email addresses (except the one you
type yourself in a source request, below), tokens and error messages. There is no free-text field on any automatic event.

## The one count of your answer (sent whichever you choose)

We can only see people who share. Without knowing how many said no, we would misread our own numbers. So the first time you answer, the app sends one request:

```json
{"event": "consent_outcome", "distinct_id": "anonymous-counter", "properties": {"outcome": "decline", "is_internal": false, "$process_person_profile": false, "$geoip_disable": true}}
```

- `outcome` is `share` or `decline`.
- `is_internal` is `false` for you. It is `true` only on the developers' own computers, so our testing isn't counted. It carries no ID.
- That is all it says.
- `distinct_id` is the same fixed word for everyone, not your install ID, so this count can't be tied to you or to any other event.
- `$geoip_disable` tells PostHog not to work out a country or city from your address for this request.
- Like everything else, it shows in `mdpipeline usage log` and in Settings → Privacy & usage, labelled "one-time count, no install ID".
- It is sent **once per install**, when you first answer (on the card, or with your first `mdpipeline usage on` or `off`). Changing your mind later sends nothing.
- **If you never answer, it is not sent.** If you want no request at all, skip the card.
- Like any web request, it reaches PostHog with your IP address. Our PostHog project is set to discard IP addresses, so the address is not stored.
- Installs from before version 0.1.24 never send it, whether or not they answered. Their choice was made under the old text.

## Automatic events (only if you chose "Share usage")

Each event is a name plus a few fixed choices, counts or durations. Counts are grouped (for example "1-10", "11-100"). Every event also carries a
random install ID (you can replace it any time with `mdpipeline usage reset-id`), the app version, and a random number that changes each time
you open the app. We do not build a profile of a person. Like any web request, each one reaches PostHog with your IP address. Our PostHog project discards it, and no location is worked out from it. Versions before 0.1.24 didn't ask for this, so PostHog worked out an approximate location (country and city) for their events. Update to stop it.

| When | Event | What it carries |
|---|---|---|
| You open the app | `app_opened` | whether it is the first time |
| You open a new version | `app_updated` | the previous version and how you installed; if the install script downloaded the update, also which release file it was (the version and the file name of our wheel) |
| You install | `install_completed` | your operating system and how you installed: with the install script, with uv or uvx, with pipx, with pip, from the MCP Registry, or from the source; if the install script downloaded the app, also which release file it was (the version and the file name of our wheel) |
| You answer the usage question and choose Share | `consent_decided` | that you chose "Share" |
| You move through the first run | `onboarding_step_viewed`, `onboarding_step_completed`, `session_ended_before_first_sync`, `secret_store_used` | which step, and how long it took; at the where-files-go step, whether you chose a folder or GitHub and whether you changed the suggested folder (yes or no, never the path); whether your secrets are kept by the system keychain or, when there is none, in a file only your user can read (nothing you typed) |
| Background sync starts | `background_started` | how it was started: at login, by the system service, by the app, or by hand; whether this computer has a desktop session (yes, no, or unknown); and whether Linux keeps your background sync running after you log out ("linger" is on, off, or unknown). The app only reads that setting and never changes it. Nothing else |
| Background sync is restored | `background_self_healed` | that something had to be put back: the login item that starts background sync was re-created, or the background process was found stopped and started again; and whether a command, the app or your agent's MCP session did it. No paths, no names |
| You start adding a source | `source_add_started` | which kind of source (Jira, folder...), and where you started |
| You sign in to a source | `source_auth_started`, `source_auth_completed`, `source_auth_failed` | the kind of source, token or not, and a short error class such as "wrong credentials" |
| A source is connected | `source_connected`, `source_added`, `source_toggled`, `source_removed`, `pipeline_created` | the kind of source, how many sources or pipelines, on or off, and how old it was (a range) |
| You choose where files go | `target_connected` | folder or GitHub |
| You narrow what is read | `source_scope_edited` | the kind of filter and which fields it uses (such as "status"), never the values |
| You turn a filter on or off | `filter_added`, `filter_removed` | which kind of filter (settled, new only, modified after), where you were (first setup or later) and how many filters are set (a range). Never the values: no minutes, dates or paths |
| You preview a filter | `filter_preview_viewed` | how many files match and how many it keeps out, as ranges |
| You save a filter that matches nothing | `filter_saved_zero_match` | only that it happened |
| You choose a folder | `folder_pick` | whether you browsed, typed the path or took a recent folder. Never the path or the folder's name |
| You choose Jira projects | `jira_project_pick` | whether you ticked projects in the list or wrote your own query, and how many (a range). Never the project names or keys |
| You choose a GitHub branch | `branch_pick` | whether you chose it from the repository's list or typed it. Never the branch name |
| You preview the first sync | `dry_run_viewed` | how many files, as a range |
| Your first files are written | `first_sync_completed`, `first_own_sync_completed` | the kind of source, how many files (range) and how long it took |
| You run a built-in example (`mdpipeline recipe`) | `first_recipe_sync_completed`; also `recipe_id` on pipeline, scope and sync events | which built-in example you ran, from our fixed list, how many files (a range) and how long it took. On your own pipelines, `recipe_id` is always "none". Never your sites, projects or queries |
| A sync runs | `sync_completed`, `sync_failed` | what started it (you or the schedule), counts as ranges, duration, and an error class |
| A sync skips a file because its front matter has a mistake | `front_matter_warning` | how many files were skipped in that run (a number). Never the file names, paths or lines |
| A sync waits for your OK | `guard_triggered`, `guard_resolved` | that it happened, and whether you approved or cancelled |
| A notice appears | `notice_shown` | which kind (failed, stale...). When your agent starts the MCP server before the app is set up: that this happened, at most once each time the agent starts it. For the one-line reminder that background sync stops when you log out of a Linux server: that it was shown, and on which screen (first-run Ready, Home, Settings or the command line), at most once a day per screen. For the notice that background sync isn't running: that it was shown, and on which screen (Home, Settings or the command line), once each time background sync stops |
| A newer version is shown | `update_notice_shown` | the version you run, the newer version, and where it was shown (command line or app), at most once a day for each. Nothing else |
| You run the newer version | `update_notice_acted` | the version you ran before and the version the notice named. Nothing else |
| You hide that reminder | `notice_hidden` | that you pressed Hide on Home. Nothing else |
| You act on a notice | `notice_acted` | that you used "Start sync again" in the app, or ran the restart command in a terminal, while the "background sync isn't running" notice was showing. Nothing else |
| You change the sync interval | `schedule_changed` | the old and the new interval |
| You open Activity or the pipeline view | `activity_viewed`, `view_mode_opened` | where you came from |
| You open a help page or see an error | `help_opened`, `error_shown` | which topic, which area and error class. If a part of the app's page did not load: that this happened and which part (the folder browser, the first-run screens, or another part), once each time the page opens. Never file names or addresses |
| You connect or copy for your agent | `agent_connected`, `agent_snippet_copied` | which agent (Claude Code or Codex) and whether it was one click or a copy |
| Your agent reads the files | `agent_read`, `first_agent_read` | how many reads that day, and how long after the first sync. Nothing about what was read |
| A one-question card is shown | `feedback_shown` | which question it was (one of a fixed list). Each card appears only once on a computer, so this is sent once per card. Never the question's text or your answer |
| You try the sample | `try_started`, `try_completed` | that you started it, and how long it took |

Wherever we send the kind of source, for Jira we also send whether the site is read with a login or as a public site with no login (`auth_mode`).

Every event also says, as a plain yes or no, whether the install belongs to the developers (`is_internal`), so our own testing is not counted as users.
It is `no` for you and says nothing about you.

The exact list, with every field and allowed value, is in [usage-events.md](usage-events.md). That file is generated from the allowlist in the
code and a test fails if the two differ. Anything not on that list is dropped before it is stored.

## Things you send on purpose

Two screens let you send words, only when you press **Send**. These go out even if sharing is off, because you pressed the button.

- **Request a source** (`source_requested`): the source you picked from the list, or the name you typed (up to 100 characters), and an email
  address only if you choose to add one so we can tell you when it is ready.
- **One-question feedback** (`feedback_answered`): which question, the answer you picked, and a comment only if you write one (up to 500 characters). The questions are: why you removed your last source; whether the first sync was what you expected; which fits best when no connected agent has read your files three days after the first sync (one answer is "my agent already reads the files from the folder"); and, once, the next time you open the app after you left the first run before your first files, "what got in the way?" (answers include "I was only looking around"). Whether you left the first run early is remembered on your computer only, to decide whether to ask; nothing is sent about it unless you press Send on the question.

## How it is sent, and how to see it

Events wait in a small file on your computer and are sent in batches over https to PostHog's US cloud (`us.i.posthog.com`), and only there. A
failed batch stays queued. The app never waits for the network.

- `mdpipeline usage log` (or Settings → Privacy & usage) shows the last 50 events sent, exactly as sent.
- `mdpipeline usage off` stops it at once and drops anything waiting.

## The check for a newer version (not usage data)

Once a day at most, the app asks `pypi.org` (`https://pypi.org/pypi/mdpipeline/json`) which version of Markdown Pipeline is the latest, and tells you in one
line (on the command line, on stderr) and a small notice in the app when there is a newer one, with the command that updates your install. It is a plain
`GET`: **no install ID, no query string and no body**, only two standard headers: `Accept: application/json` and Python's default `User-Agent`. It sends nothing about you
or your files. If you are offline, it fails silently.

- **It runs whatever you chose about sharing usage.** `mdpipeline usage off` does **not** stop it, because it sends no usage data.
- To turn it off: set the environment variable `MDPIPELINE_NO_UPDATE_CHECK=1`, or run `mdpipeline update-check off` (`on` turns it back on; no argument shows the setting).
- It is skipped when the `CI` environment variable is set, and the command-line line never appears for `mdpipeline mcp` or the app window.
- Two usage events say whether the notice reached you: `update_notice_shown` and `update_notice_acted` (see the table above). They are sent only if you chose to share.

Apart from this and the check above, the app makes network calls only to the services you connect: your Atlassian site (we only read; this includes one call that lists the
projects your account can read, so you can tick them instead of typing keys; the names stay on your computer), and `api.github.com` (plus the two
GitHub sign-in addresses) if you use a GitHub repository as the destination. Everything is https. The app's window listens on your own
computer only (`127.0.0.1`).
