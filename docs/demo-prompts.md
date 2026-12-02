# Roxxe demo prompts (bigger jobs)

Roxxe now reads a bigger job, shows its plan, then does each step with progress.
Nothing is ever sent: emails go to Mail's **Drafts** folder.
The wording can change ("find", "get me", "I need", "look for"...); these are just examples.

## Tested live on this Mac (safest for the meeting)
| Say this | What happens | Time |
|---|---|---|
| find 5 plumbers in st paul minnesota and draft emails asking for a quote | Finds 5 real plumbers, writes one email for each, saves 5 drafts in Mail | ~40 s |
| plan a 3 day trip to chicago and save it as a note | Looks it up, writes a day-by-day plan, saves it in Notes | ~40 s |
| find 8 coffee shops in Duluth Minnesota and list them | 8 real shops, with their neighborhood | ~85 s |
| compare 5 budget laptops for college students | 5 real laptops with their specs | ~60 s |
| I want you to research the best electric cars under 40k, write a short comparison, and remind me tomorrow at 6pm to look at it | Plans 3 steps by itself: research, comparison, reminder | ~2.5 min |
| find 20 youtubers under 50k subscribers and draft an email for them | Asks first: "What kind of YouTubers?" with tap-to-answer buttons | instant |

## Also understood (same machinery; not every one run live)
- find 10 coffee shops in duluth and put them in a spreadsheet
- find 8 dentists in minneapolis and save the list in a note
- research 10 marketing agencies in austin and draft an email to each pitching my web design services
- make me a weekly meal plan and put it in my notes
- create a study plan for my biology final and save it to notes
- write a workout plan for building muscle and put it in a note
- put together a packing list for a beach vacation and save it in notes
- make a budget for a college student and put it in a spreadsheet
- find 10 wedding venues in nashville and put them in a spreadsheet
- list 10 colleges with good nursing programs in minnesota in a spreadsheet
- find 20 youtubers under 50k subscribers who make fitness videos and draft an email to each *(see note)*
- find me 15 small gaming youtubers and put them in a spreadsheet *(see note)*

## Things to know
- These run on the Mac's own AI, so a big job takes 30 seconds to 3 minutes. Roxxe shows each step as it goes.
- Lists come from web search results. Double-check prices and hours before relying on them.
- **YouTube note:** the YouTuber finder reads YouTube's public search page. It found 5 fitness channels under 50k in a
  test, not 20, because most search results are big channels.
- Roxxe asks before saving anything. Press Stop and it stops between steps.

## Plugins (sidebar > Plugins)
Connect once, then just ask. Keys stay in the Mac's Keychain. Anything that sends asks "Send it?" first.
- **Gmail**: "check my email", "search my email for receipts", "email sam@example.com about lunch tomorrow" (Gmail
  draft, then "Send it?"). Big jobs like "find 5 plumbers and draft emails" save straight to Gmail drafts.
- **Google Calendar**: "what's on my calendar tomorrow", "add dentist to my calendar friday at 3pm"
- **Slack**: "send a slack message to #general saying I'm running late", "what's new in slack #general"
- **Notion**: "search notion for meeting notes", "save to notion: launch party ideas"
- **Discord**: "post to discord: game night is at 8"
- **Spotify**: turn it on, then "play lofi beats" plays in Spotify; "what's playing on spotify"
- **Reminders & Notes** (on already): "what are my reminders", "search my notes for wifi"
- Little plugins: "flip a coin", "roll a d20", "pick for me: pizza or tacos", "what plugins do I have"
