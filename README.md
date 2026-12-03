# DSA revision tracker

A 75-day DSA study plan in Notion, with an automatic daily revision queue, a Claude skill so you can update everything by chatting instead of editing Notion by hand, and an optional claude reminder.

- **Plan stays put.** Your current plan day only advances when you solve the problems. Miss a week and nothing shifts.
- **Revision follows the calendar.** Every morning a GitHub Action picks 3 problems you have already solved. Harder problems come up more often, and problems you needed a hint on come up more often still. It runs forever, so it keeps working after day 75.
- **Everything is logged.** Each finished revision becomes a row in a Review History database.

```
GitHub Action (daily)  -->  Notion: picks 3 solved problems, sets Review Date
Claude skill (in chat) -->  Notion: "solved 560, needed a hint", "reviewed 49"
Claude scheduled task  -->  (optional) claude push: today's revision + next plan problems
```

## How the revision picker works

Each morning `scheduler.py`:

1. Logs every problem you ticked **Reviewed** since the last run into **DSA Review History**, clears its queue fields, and stamps **Last Reviewed**. If you set **Result** to Hint or Failed, the problem is flagged **Needed Hint**.
2. Drops queued problems you never ticked (they can be picked again later).
3. Picks problems at random from the solved ones, without repeats, until today's queue has 3. Anything reviewed in the last 2 days is skipped.

Pick weight is `difficulty x hint boost`: Easy 1, Medium 2, Hard 4, and 2x on top if Needed Hint is ticked. Tune `PER_DAY`, `COOLDOWN_DAYS`, `DIFFICULTY_WEIGHT` and `HINT_BOOST` at the top of `scheduler.py`. Re-running on the same day is safe.

## Setup (about 15 minutes)

You need a Notion account, a GitHub account, and Python 3.9+ on your computer for the one-time setup. The skill needs a Claude plan with the Notion connector. The optional reminder also needs scheduled tasks.

### 1. Copy this repo
Click **Use this template** at the top of the repo page. The copy is created under **your** GitHub account and has no link back to this repo.

> **Choose "Private" when GitHub asks for the visibility.** GitHub switches off scheduled workflows in public repos after 60 days without a commit, which would silently stop your daily revision queue. Private repos do not have that limit. Your Notion secrets are encrypted either way, but there is no reason to make your copy public.

Then clone your own copy to your computer for the one-time setup in step 3. (A fork also works, but GitHub disables scheduled workflows on forks until you enable them in the Actions tab.)

### 2. Create a Notion integration
1. Go to <https://www.notion.so/profile/integrations> and create an **internal** integration. Copy its secret.
2. Create an empty Notion page where the databases should live (for example "DSA"). Open it, click **...** then **Connections**, and add your integration.

### 3. Create the databases
```bash
pip install -r requirements.txt
export NOTION_TOKEN=secret_...
export PARENT_PAGE_ID=<the page's URL or id>
python setup_notion.py --dry-run   # optional preview
python setup_notion.py
```
This creates **DSA Problems (75-Day Tracker)** and **DSA Review History**, links them, and loads 133 rows from `data/plan.csv` (114 problems plus 19 review and practice days; takes about a minute). It prints two ids. If it stops halfway, run it again; it resumes without duplicating rows.

The full day-by-day plan is in [`data/plan.md`](data/plan.md).

### 4. Add the GitHub secrets
In your repo: **Settings > Secrets and variables > Actions**, add secrets `NOTION_TOKEN`, `DATABASE_ID` and `HISTORY_DATABASE_ID` (values from steps 2 and 3). With the GitHub CLI:
```bash
gh secret set NOTION_TOKEN
gh secret set DATABASE_ID
gh secret set HISTORY_DATABASE_ID
```
Optional: add a repository **variable** `TZ_NAME` (for example `Europe/London`) so "today" matches your time zone. Default is `America/Los_Angeles`.

The workflow runs daily at 14:00 UTC (edit the `cron` line in `.github/workflows/dsa_scheduler.yml`). Scheduled runs can start several minutes late.

### 5. Test the Action
Mark a few problems **Done** in Notion (the picker only chooses solved problems), then open the repo's **Actions** tab, choose **Daily DSA Revision Picker**, and click **Run workflow**. Rows picked for today get a **Review Date**.

If the run fails with "object not found", the integration is not connected to both databases. Open each database, **...** then **Connections**, and add it. (If you created the databases with `setup_notion.py` under a page you connected, this is already done.)

### 6. Optional: two Notion views
The scheduler does not need them, but they make Notion pleasant to use:
- **Today's Revision**: filter `Review Date` is on or before today AND `Reviewed` is unchecked.
- **Next Up**: filter `Done` is unchecked, sort by `Day` ascending.

### 7. Install the Claude skill
Zip the `skills/dsa-tracker` folder and add it in Claude's skills settings, with the Notion connector enabled. Then just talk:

> "I solved 560 and 189, 560 needed a hint."
> "Reviewed 49 and 3, 3 needed a hint."
> "What should I revise and solve today?"

### 8. Optional: set up the phone reminder
**You do not need this step.** The reminder is just a convenience. Without it, ask Claude "what do I do today?" whenever you want, and the skill from step 7 gives you the same list: today's revision problems plus your next unfinished plan day.

The reminder is a Claude scheduled task that pushes that list to your phone every day. It runs by itself, so it uses some of your Claude usage on every run. It needs no computer to be on (it runs in the cloud), but it does cost usage. The morning GitHub job, in contrast, uses no Claude usage at all. If you want the push, generate the prompt:

```bash
python render_reminder_prompt.py --tz America/Los_Angeles
```
Paste the output as the prompt of a new Claude **scheduled task**, set it to run daily at the time you want, enable phone push notifications, and attach the Notion connector. The task only reads Notion. It sends today's revision problems and the next unfinished plan day.

## Choosing times
Two things run on their own clocks:

| What | Where it is set | Default |
|---|---|---|
| Revision picker (GitHub Action) | the `cron` line in `.github/workflows/dsa_scheduler.yml`, in **UTC** | 14:00 UTC (6 AM Pacific in winter, 7 AM in summer) |
| Reminder push (optional Claude scheduled task) | the task's schedule in Claude, in your time zone | whatever you choose |

Pick any times you like, with one rule: **run the reminder at least an hour after the Action.** GitHub can start scheduled runs several minutes late, and the reminder reads whatever the Action has written by then. Nothing blocks you from breaking the rule, because the two services do not know about each other. If the reminder runs first, it shows yesterday's unfinished revision problems, or says the queue for today is not ready yet. Nothing is lost or corrupted, but the list is stale.

An evening reminder works well: the Action queues problems in the morning, and the reminder tells you what is still left. Because the cron is in UTC, the local time shifts by an hour when daylight saving changes.

## Daily use
1. Morning: the Action queues 3 revision problems.
2. Solve plan problems; tell Claude (or tick **Done**, plus **Needed Hint** if you needed one).
3. Revise the queued problems; tell Claude, or tick **Reviewed** and optionally set **Result**.
4. Any time: ask Claude "what do I do today?" to see what is left. (If you set up the optional reminder, it sends the same list to your phone each evening.)

## Notes and limits
- **Review and practice days are rows too.** Days that only re-solve earlier problems (Day 12, 18, 30 and so on) and the practice days 67-75 are rows with no LC number, for example "Day 12 Review: re-solve 1 Two Sum, 238 ...". Tick **Done** when you finish one. They count towards your current plan day, so the plan does not move past them, and the revision picker never queues them.
- **When the plan is finished** the reminder says "Plan complete: revision only", and the daily revision keeps running on all 114 problems.
- Difficulty is LeetCode's rating. Edit the **Difficulty** column in Notion if you disagree.
- `setup_notion.py` is covered by tests against a mocked Notion API, but its first real run against Notion is yours. If Notion rejects something, the script prints the API's error message; please open an issue with it.

## Development
```bash
python -m unittest discover -s tests -t .
```

## Layout
| Path | Purpose |
|---|---|
| `scheduler.py` | Daily picker, run by GitHub Actions |
| `setup_notion.py` | One-time creation and loading of both databases |
| `data/plan.csv` | The plan: 114 problems (day, LC number, topic, difficulty, link) and 19 review/practice day rows |
| `data/plan.md` | Human-readable day-by-day plan |
| `skills/dsa-tracker/SKILL.md` | Claude skill for updating and querying the tracker |
| `prompts/daily-reminder.md`, `render_reminder_prompt.py` | Reminder prompt template and renderer |
| `.github/workflows/dsa_scheduler.yml` | The daily workflow |
