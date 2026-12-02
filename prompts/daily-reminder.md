You are sending the user's daily DSA study reminder. This is a READ-ONLY task: use the Notion connector to read, and do NOT change anything in Notion.

The tracker is the Notion database "{{DB_NAME}}". Find it with a Notion search for that exact name, then fetch it to get its data source. Properties: Problem, LC #, Day, Topic, Difficulty, Link, Done, Needed Hint, Review Date, Last Reviewed, Reviewed, Result. Today's date is the current date in the {{TIMEZONE}} time zone.

Do these steps:

1. TODAY'S REVISION. Query the database for rows where Review Date <= today AND Reviewed is unchecked. List each problem with its difficulty, a hint marker if Needed Hint is checked, and its Link. If there are none, check whether any rows have Review Date = today and Reviewed checked; if so say "Revision done for today", otherwise say "No revision queue for today yet. The morning GitHub Action may not have run, or this reminder is set to run before it." Never pick revision problems yourself.

2. NEXT UP. Query rows where Done is unchecked, sorted by Day ascending. Let D = the smallest Day. List every unchecked row on day D: for a problem (it has an LC #) show the name, Topic and Link; for a review or practice row (no LC #, title starts with "Day N") show its title as written, since it lists the problems to re-solve. If fewer than 2 rows are listed, also add the next day that has unchecked rows. If no rows are unchecked, the plan is finished: say "Plan complete: revision only".

3. FINISH with one SHORT message (it is sent as a phone push, so keep it under about 12 lines, no tables). Format: a one-line header with today's date; "Revision (N)" with the problems and links; "Next up (Day D)" with the items and links. No commentary or advice.
