# Markdown Pipeline 0.1.29
Markdown Pipeline 0.1.29. Version 0.1.28 was never published; this release carries its changes. Linux only for now: Windows and macOS are not supported in this release. Update with `mdpipeline update`. Nothing else to do.
## Changes
- New: for a folder source, you can now narrow what it brings in. In the editor, "Narrow what this source brings in" lets you skip files still being edited ("settled"), only take files changed after a date, or only take new files. A preview shows how many files match and how many are left out. A file that a filter leaves out is kept in your output folder, never deleted. (MD-261, MD-263)
- New: Jira sources can be narrowed by status, status category and priority, in the editor and from the command line. Once a source has synced, its filters stay as you set them. The preview says how many issues are left out. (MD-262, MD-263)
- New: `mdpipeline forget-brain` removes an output folder from the list of folders that sync on a schedule. It refuses while that folder still has pipelines, and it never touches your files or saved tokens. (MD-194)
- Changed: `mdpipeline update` says "Already on version X" when nothing newer was installed, and does not restart background sync. (MD-209)
- Changed: when Jira rejects your token, the message gives only the cause, plus one next step that fits how your token is kept. The card in the app offers one fix: Replace token, then Sync now. (MD-177, MD-254)
- Changed: each problem now shows one next step. The row names the button to press on its card, and a stopped background sync says "Restart it in Settings". Help text says "output folder". (MD-255, MD-256)
- Changed: the command line says "waiting for your OK" instead of "guard", the same plain words as the app. Settings and the editor use one name per setting ("Where the files go", "Folder structure"), and the card for a conflict says what happens if you do nothing. (MD-264, MD-265, MD-160)
- Changed: if GitHub answers "not found", the message tells you to install the App. (MD-158)
- Fixed: a scheduled sync now waits a short while for your desktop keychain, so it no longer fails just because the keychain was still locked at startup. If it is still locked, the sync reports that clearly. (MD-193)
- Fixed: on the first Jira sync, quiet issues are no longer removed because the time window kept moving. The window is now fixed to the day you saved the source. (MD-253)
- Fixed: after `mdpipeline update`, background sync restarts when it runs as a systemd user service, and syncs that were waiting are planned again. (MD-175, MD-176, MD-206)
## Usage data (only if you chose "Share usage")
- New events: `filter_added`, `filter_removed`, `filter_preview_viewed` and `filter_saved_zero_match`. They say which kind of filter, where you were, and counts as ranges. Never the values: no minutes, dates, paths or file names. See what-we-send.md. If you did not choose "Share usage", nothing is sent.
