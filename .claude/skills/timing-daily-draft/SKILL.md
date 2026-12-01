---
name: timing-daily-draft
description: >
  Draft a day's Timing time entries from auto-tracked activity, as a day proposal the user reviews before anything is
  written. Use whenever the user says "draft yesterday", "do my timing entries", "time entries for <date>", "apply the
  proposal", "reconcile", or asks to backfill time entries for a range of days. Also covers applying an approved day
  proposal to Timing, reconciling what the user changed afterward, and the scheduled auto-apply run.
---

# Timing daily draft

Turn one day of auto-tracked activity into a **day proposal**, get it reviewed, **apply** it to Timing, and learn from **reconciliation**. Vocabulary is defined in [CONTEXT.md](../../../CONTEXT.md); use those terms. Decisions and their reasons are in [docs/adr/](../../../docs/adr/), especially ADR 0001 (billing integrity), ADR 0002 (private playbook), ADR 0003 (human-reviewed proposals), and ADR 0004 (mechanical segmentation and the accuracy gates below).

## Before anything

1. Call `mcp__timing-local__start_here`. Timing's `AGENTS.md` points at the playbook.
2. Read `local/playbook.md` in full. It holds the settled conventions, learned signals, title vocabulary, and the lessons log. It is private (gitignored) and may contain names; never copy its contents into committed files.
3. `local/` holds everything private: `playbook.md` and `proposals/YYYY-MM-DD.md`. Create the folder if missing.

## The daily loop

One day at a time. Never write to Timing without an explicit "apply" from the user for that day, except in [auto-apply mode](#auto-apply-mode), where the user has given a standing go-ahead.

Keep the user informed: before each step below, print a one-line progress note (for example "Gathering Sep 14: 3 calendar events, running the segmenter" or "Content-checking 7 FilOz candidates"). A long silent stretch of thinking looks like a hang.

### 1. Reconcile the last applied day (if any)

Find the most recent proposal marked `Status: applied` in `local/proposals/`. Compare it with `time_entries_list` for that day, and only look at entries with `via=mac-mcp` or notes containing `[claude-draft]`, plus any entries the user added in the gaps. For every difference (deleted, moved, retitled, re-projected, added), show it to the user and ask: mistake, or lesson? Ask too whether a Timing rule should change so it doesn't recur. Write each lesson into the playbook, both as a convention or signal update and as a row in the lessons log. Mark the proposal `Status: reconciled` only when the user has said the day looks good and Timing matches the proposal, or every difference has been talked through. A "looks good" is not enough on its own: check Timing first, and if the user changed anything, reconcile those changes before closing the day.

### 2. Gather the day

- `time_entries_list` for the day: existing entries are fixed. Only fill around them.
- Google Calendar `list_events` on the FilOz work calendar for the day (its calendar ID is in the playbook): meetings, with who declined what.
- Google Calendar `list_events` on the Madison calendars for the day (IDs in the playbook): practices, games, and tryouts. These are in person, so they have no computer activity; enter each as a Madison entry (not billable) with the calendar title and the exact calendar span, unless it overlaps an existing entry.
- Get the day's boundaries mechanically: call `activity_slice` for the whole day (`includePaths: true`, so Orca rows carry their repo titles, and a high `limit`). The result is too large to show inline, so Claude Code saves it to a file and reports the path. Run `uv run python -m filoz_time_tracking.segment_activity --detail --min-span 3 <saved files...>` on it. The output lists candidate entries per class (F FilOz, M Madison, P personal) with the ADR 0001 detour and gap rules applied, absorbed glance totals, and `FLAG>10%` where absorbed time is over 10% of a FilOz entry. With `--detail`, each candidate lists its top app / context / Timing-project lines by time. That is the main input for the content check; do not write ad-hoc scripts or `awk` passes over the raw rows to get the same thing. It classifies mostly by app (a row Timing filed under Madison or another non-FilOz project moves out of FilOz, never into it, WhatsApp counts as Madison, Orca is classified by where its repo lives on disk, and 1Password's "FilOz Inc" vaults count as FilOz), so Messages contacts, untitled Orca rows, and other Brave pages still need checking against the playbook; treat its output as a starting point. The Timing-project column is only a hint: it reflects Timing's auto-categorization rules, which can be wrong (for example, `github.com` routes Solstice issues to FOC).
- Page titles are not in the raw activity (only domains). When a candidate's `--detail` is not enough to pick the subproject or title (typically `github.com`, `docs.google.com`, `localhost`, or Slack with no title), call `activity_hierarchy` scoped to that candidate's own time range (`dateRange: "YYYY-MM-DDTHH:MM – YYYY-MM-DDTHH:MM"`, `groupByProject: false`, `includeTimeEntries: false`, `maxDepth: 4`). Do not pull a full-day 15-minute breakdown; it is large and repeats what the segmenter already gives. WhatsApp defaults to Madison; add `--whatsapp-personal` only when the user says a day's WhatsApp was not Madison.
- Check the phone for meetings. The activity tools leave out phone Screen Time unless asked, and the full-day slice can't include it. For every calendar meeting with no Mac meeting activity (no Zoom, Meet or Granola rows), and for every Mac gap of 10 minutes or more during the working day, call `activity_hierarchy` over just that window with `includeMobileDevices: true`, `blockSize: "fiveMinutes"`, `includeTimeEntries: false`. A meeting app in the foreground (Zoom, Google Meet, a Slack huddle) means the meeting was attended on the phone: enter it as the meeting for the phone's span, filling the Mac gap. Other phone use is not billed. Say in the entry's notes that the evidence is the phone.
- Orca rows carry `repo ▸ branch ▸ tab` titles in the full-day slice, and the segmenter classifies them by where the repo lives (`ORCA_REPO_ROOTS` in `segment_activity.py`): FilOz projects are F, `~/Documents/MadisonUltimate` is M, personal projects are P, and this repo stays F for the content check. An untitled Orca row gets its repo from the Claude Code or Codex session you were working in at the time (`session_logs.py`), shown in `--detail` as `repo ▸ (session log)` and classified the same way; rows no session overlaps, and home-directory sessions, still count as FilOz and need the content check (see the playbook). Pass `--no-session-logs` to both tools to turn this off.
- For Med or Low confidence calls, look up precedents, keeping the result small: `time_entry_stats_total_time` with a `searchQuery` on the title (it returns one figure, answering "has this title been used, and how much"), `time_entries_list` narrowed to a short date range or one project and a low `limit` (entry notes often carry long meeting boilerplate, so a whole-project listing can be tens of kilobytes), or `activity_hierarchy` over a past range with a `regexFilter` on the signal, `includeTimeEntries: true`, and a low `limit`, which shows which of the user's entries covered similar activity.

### 3. Draft the entries

Apply the playbook's settled conventions first, then its learned signals. The non-negotiables from ADR 0001:

- Only FilOz work is billable (`billable`); everything else gets `not_billable`. Personal time gets no entry at all.
- A detour longer than 2 minutes ends a FilOz entry. Detours of 2 minutes or less are absorbed, but their total goes in the entry's notes; flag the entry if absorbed time is over 10% of it.
- Gaps of 5 minutes or less are bridged; longer gaps end the entry. Off-computer time is never billed, with one exception: a meeting attended on the phone (see the phone check under Gather the day) is billed for the phone's span.
- A FilOz stretch longer than 3 minutes gets a billable entry, even when it stands alone; 3 minutes or less is not billed. `--min-span 3` on the segmenter and `check_proposal`'s default of 3 apply this.
- Meetings: calendar title, real attended span from Zoom/Meet activity, notes with the agenda or doc link and no join boilerplate. Declined events or events with no activity are listed, not entered.

Titles, in this order:

1. Meetings take the calendar title as it is.
2. Other work reuses a title from the playbook's title vocabulary, choosing the closest match for the content (with typos corrected).
3. Only when nothing there fits, write a new title: a few words naming the work done, not the project (the project is already on the entry), in the style of the existing titles. Mark it in the proposal header as `🆕 (new title)` so the reviewer can accept or change it.

At reconciliation, add accepted new titles to the playbook vocabulary, and log the user's retitles as lessons.

Every entry gets a Confidence, shown with a color marker: 🟢 High, 🟡 Med, 🔴 Low. Med and Low entries carry the reasoning, the precedent or signal relied on, and what would change the call. Ambiguous stretches stay uncovered and are listed with a best guess.

### 4. Write the day proposal

Write `local/proposals/YYYY-MM-DD.md` using the template below, run the boundary check (see the gates), then tell the user it is ready to annotate (they use Plannotator). Revise until they say to apply.

### 5. Apply

Only after the user says to apply that day's proposal: `time_entry_create` one entry at a time with the proposal's exact start, end, project, title, billing status, and notes. Every entry's notes end with `[claude-draft]`. Never pass `overwriteOverlapping`. Record each created entry's ID on its entry's header line in the proposal, set `Status: applied`, and report any failures.

## Accuracy gates

Entries drive a real invoice. ADR 0004 explains why each gate exists. Do not present a proposal until the pre-proposal gates pass, and do not apply until the pre-apply gates pass. If a gate cannot be satisfied, say which one in the proposal instead of skipping it.

**Before presenting a proposal:**

- [ ] **Boundaries from the segmenter.** Every entry's start and end come from `segment_activity` output (or `activity_slice` for a mid-row edge), never from eyeballing 15-minute blocks.
- [ ] **Boundary check passes.** Run `uv run python -m filoz_time_tracking.check_proposal local/proposals/YYYY-MM-DD.md <saved slice files...>` (pass the same `--whatsapp-personal`, `--detour-max` or `--gap-max` flags the segmenter ran with). It must exit 0. For each difference it reports, either bill the time or list the range under `## Boundary deviations` with the reason (a relabel, a meeting edge). Never trim a bridged lead-in or tail because the activity in it is sparse.
- [ ] **Content check on every FilOz candidate.** Check the titles and domains under each F stretch. Confirm Brave Plannotator and localhost pages, Cursor/Orca/terminal repos (Orca by its repo title; all by where they live on disk), WhatsApp chats, and Messages contacts against the playbook. Relabel anything the app-only classifier got wrong, and note it.
- [ ] **Absorbed time totalled and flagged.** Each FilOz entry's notes carry its absorbed glance total; anything with `FLAG>10%` is flagged with a proposed handling.
- [ ] **Meetings reconciled with activity.** Every calendar event is either entered with its real attended span or listed under "Calendar events not entered" with the reason.
- [ ] **Confidence on every entry.** Med and Low entries show a precedent lookup or the signal relied on, and what would change the call.
- [ ] **Existing entries untouched.** Nothing proposed overlaps an existing entry.
- [ ] **FilOz total stated** at the top, so the billed impact of the day is visible at a glance.

**Before applying:**

- [ ] **Explicit go-ahead** from the user for that specific day, or the standing go-ahead of auto-apply mode.
- [ ] **Exact values.** Create entries with the proposal's start, end, project, title, billing status, and notes; notes end with `[claude-draft]`; never `overwriteOverlapping`.
- [ ] **Record and verify.** Write each created ID into the proposal, then `time_entries_list` the day and confirm the FilOz total matches the proposal.

**After:** reconciliation at the start of the next run (step 1) is the last gate. A mislabel that repeats is fixed at its source: the segmenter's app lists or the playbook.

## Day proposal template

Write the day as ONE chronological timeline, with evidence, flags, and questions inline under each entry. Do not split entries and their reasoning into separate sections: the reviewer wants to read each entry with its evidence in one place. Label entries E1, E2, ... (never `#1`, which markdown renderers auto-link to GitHub issues). Uncovered stretches sit in time order between entries as italic one-liners.

```markdown
# Day proposal: YYYY-MM-DD (Weekday)

Status: draft | applied | reconciled

**FilOz billable: Xh Ym across N entries.** Other (not billable): ... Existing entries: ...

## Morning

### E1 · 08:05–08:39 · Morning comms
**FilOz ▸ Communication** · billable · 34m · Confidence: 🟢 High · Entry ID: (filled on apply)

One or two lines of evidence. Absorbed glances total.

> ⚠️ **Flag:** anything over a threshold, with the proposed handling.
> ❓ **Question:** a decision for the reviewer, with the default being proposed.

*Uncovered 08:39–08:43: what was there, best guess, why not entered.*

## Midday / Afternoon / Evening
...

## Boundary deviations

- 14:37–14:41: relabelled to Madison (M1); Madison Gmail and Cursor after 14:37

## Calendar events not entered
```

## After a batch of days

When a backfill finishes, or every few days in the daily cadence, re-read the lessons log and fold repeated lessons into the playbook's conventions so the next proposals start smarter.

## Auto-apply mode

The scheduled weekday run uses this mode (ADR 0003 explains when it applies). No one is present, and the user has given a standing go-ahead: draft each day and apply it without waiting. The user reviews afterwards, through the Plannotator Inbox and by editing Timing directly. Every accuracy gate above still applies. What changes is when the user sees the work, so record everything you do where the user can audit it.

**What the run may do:**

- Timing: create entries for the days it drafts. Update or delete an entry only when its notes contain `[claude-draft]` and the user's Inbox feedback asks for that change. Never touch other entries, never pass `overwriteOverlapping`.
- Timing rules: propose them in the Run notes with a dry-run figure. Don't apply them.
- Playbook: edit freely, but list every change in the day's Run notes (f), quoting the old and new line, so the user can catch anything they don't like. Mark new lines `Source: auto, YYYY-MM-DD`.
- Repo: no commits, pushes, or edits to committed files. Propose code changes in the Run notes.

**Steps:**

0. **Read feedback.** Read the Inbox thread `timing-daily` (`read_thread`). For each reply, annotation, or question answer the user has left, act on it as you would in a live review: fix the proposal and its `[claude-draft]` entries, update the playbook, then `resolve_message`. If a reply is unclear, reply in the thread with your question instead of guessing. When the user says a day looks good, check Timing against that day's proposal before marking it reconciled (step 1).
1. **Reconcile.** For every `Status: applied` proposal, compare Timing with it. Write each difference under a `## Reconciliation` section at the top of that proposal, with your best reading of why the user changed it, and ask about each one in the Inbox (mistake or lesson, and whether a rule should change). Leave the status as applied. Set `Status: reconciled` only once the user has said the day looks good and every difference has been answered. Entries the user added in non-FilOz projects are their own logging: note them, no question needed.
2. **Pick the days:** every proposal whose status is exactly `Status: draft` (an earlier run was cut off, for example by the Mac sleeping), then every day after the newest proposal, through yesterday, oldest first, at most 7. Redraft an interrupted day from scratch. Before applying it, list its `[claude-draft]` entries in Timing: the cut-off run may have created some. Keep each one that matches a redrafted entry exactly and record its ID, create only the rest, and treat any other `[claude-draft]` entry as an overlap.
3. **Each day, in order:**
   1. Draft it through every pre-proposal gate. Write the proposal with the `## Run notes` section directly under the Status line: (a) tool, connector, or sign-in failures and what you did instead; (b) gates not satisfied and check_proposal deviations; (c) reconciliation differences, with dates; (d) days skipped or missing; (e) judgement calls not visible on one entry; (f) playbook changes made, old and new; (g) proposed Timing rule or code fixes. Write "None." for an empty item. Questions stay in the proposal as `:::question` blocks with your default marked `Recommended:`; apply the default.
   2. Apply only when check_proposal exits 0, the FilOz work calendar was readable, and a `time_entries_list` right before creating shows nothing the entries would overlap. Otherwise set `Status: draft (held: <the check that failed>)`, say which check failed at the top of the Run notes, and go on to the next day. A held day waits for the user; later runs don't retry it (the scheduled run's precheck treats it as done).
   3. Apply as in step 5, with one change: end the notes of every 🔴 Low entry, and of every entry a defaulted question shaped, with `[check] [claude-draft]`, so the user can filter on `[check]` in Timing. Set `Status: applied (auto)` and verify the FilOz total. If a create fails or the total doesn't match, stop creating for that day, set `Status: draft (held: apply failed)`, and say so at the top of its Run notes.
4. **Report.** Send one Inbox message to thread `timing-daily` (`send_message`, non-blocking). Attach every proposal drafted or applied this run, so the user can annotate them. In the message, include:
   - each day's status and FilOz total;
   - the `[check]` entries to look at first;
   - the reconciliation questions, and the questions where a default was applied, as `:::question` blocks;
   - playbook changes made;
   - proposed rule or code fixes.

   Print the same summary at the end of the run, then stop. Don't open a blocking review and don't wait for replies.

