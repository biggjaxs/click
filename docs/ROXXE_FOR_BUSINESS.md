# Roxxe for Business: the plan

Status: **approved** (Dec 20, 2026). **Phase 1 is built** on branch `feature/ai-license` (see TODO.md). Answers used
for the open questions: name "Roxxe for Business", Mac-first pilots, the lists below as written, business mode first.

## The idea in one line

> **Roxxe trains every employee to use AI safely, certifies them with an AI License, and then stays on their computer as
> a private AI helper for their everyday work. Nothing leaves the company's computers.**

Why a business buys it:
- **Owners are scared of staff pasting customer data into ChatGPT.** Roxxe teaches the rules *and* runs on the
  computer itself, so the data never goes anywhere.
- **Owners want proof their team actually learned it.** The license, the test scores and the dashboard are that proof.
- **It keeps paying off after training.** The same Roxxe becomes the work assistant, so it doesn't sit unused.

## Who uses it

| Person | What they do in Roxxe |
|---|---|
| **The owner (or manager)** | Sets up the company once, invites employees, sees who's licensed and whose license is running out, and adds company info (prices, policies, FAQs) that everyone's Roxxe can answer from. |
| **Each employee** | Has Roxxe on their own computer. Takes the AI License course, then uses Roxxe for daily work: emails, replies, summaries, documents, help with their apps. |

One Roxxe per employee, as decided.

## How it works, start to finish

1. **Owner installs Roxxe** and picks "I'm setting up my company". Roxxe asks for the company name and makes a
   **join code** (like `BAKERY-4821`).
2. **Each employee installs Roxxe** and picks "I'm joining my company", then types the join code and their name.
3. **The employee's Roxxe goes straight into the AI License course** (the Academy). No setup tour, no music, no
   distractions.
4. **When they pass,** their license appears on the owner's **Control Center** within seconds.
5. **After that,** Roxxe is their work assistant. Its home screen shows: their license, their prompt library, and
   "things to try at work".
6. **30 days before a license expires,** both the employee and the owner get a reminder. Renewing means retaking the
   test with any new lessons added that year.
7. **New hire?** The owner shares the join code, and the new person is trained and licensed in their first week.

## The parts to build

These match the names already on the Roxxe for Business website, so the site and the app tell the same story.

### 1. Business mode (the clean-up)
Roxxe switches to work features only. Everything else is **hidden, not deleted**: it lives in
**Settings → Extra features**, where it can be turned back on with one tap.

| Kept on (work) | Hidden (turn on in Settings) |
|---|---|
| Private AI chat, smarts, math, time math, up-to-date answers, fact checks, styles, corrections, skills | Music (all of it), Spotify |
| Big jobs: multi-step tasks, lists from the web, bulk email drafts, spreadsheets, plans, research briefs, moving info between apps | Homework help, college-level math, Terminal lessons |
| Your Mac: apps, files, make files, screenshots, shortcuts, windows, "why is it slow", backups, undo | Coupons, cheaper prices, job applications |
| Your screen: explain, "what does this button do", translate, summaries, pointing, screen tasks | Fortune cookie, image making and the gallery |
| Learning: guided lessons, courses, flashcards and practice tests, learning timeline | YouTuber finder |
| Productivity: reminders, timers, focus timer, routines, shortcuts, workflows, projects, daily briefing, time report | Browser history and clipboard history (off by default for privacy at work) |
| Email drafts, texts, Gmail, **call summaries** (meetings) | |
| Memory, plugins (Gmail, Calendar, Slack, Notion), bots | |

### 2. Academy (the AI License)
- **Level 1, Learner's Permit:** built and tested (6 lessons, 10-question test, practical task, license card).
- **Level 2, Full License:** lessons for each job type (sales, admin, customer service, marketing), plus using
  Roxxe with the company's own info. Employees pick their role when they join.
- **Level 3, Instructor:** for the one or two people who become the company's "AI person" and help train others.
- **Renewal:** licenses last a year; the renewal test includes whatever lessons were added since.

### 3. Control Center (the owner's dashboard)
A screen in the owner's Roxxe:
- Everyone on the team: **licensed / in progress (which lesson) / not started / expiring soon / expired**.
- Each person's test and practical scores.
- Buttons: invite someone, remind someone, remove someone, print a team certificate list.

### 4. Private Network (how the owner sees everyone, with no cloud)
- The employees' Roxxes find the owner's Roxxe **over the office Wi-Fi**, using the join code. Roxxe already pairs
  devices this way (the computer-and-box link), so this reuses tested code.
- **Only training results travel**: name, lessons done, scores, license dates. Never chats, memories, files or screens.
- **For staff who work remotely:** an employee can send a **license file** (a small, tamper-proof file) by email, and
  the owner drops it into the Control Center.
- Licenses are **signed** with the company's key, so a license can't be faked by editing a file.

### 5. Company knowledge
- The owner puts company documents in one folder (price list, policies, FAQs, email templates).
- Every employee's Roxxe can answer from them: "What's our refund policy?", "Write a quote using our prices."
- The documents are shared over the office network the same way as the dashboard; they stay inside the company.

### 6. Insights (later)
- An honest "time saved" report: tasks done with Roxxe, rough minutes saved, per team. This is what makes an owner
  renew.

## How it makes money (recurring)

| What | Price idea | Why it repeats |
|---|---|---|
| Per employee, per month (Academy + work assistant) | $15–30 | Every month, for every person |
| Setup and live kickoff training (optional) | $500–1,500 | Once per company, and it's where you sell the rest |
| License renewal | Included in the monthly price | Gives people a reason to stay subscribed |
| New hires | Same monthly seat | Teams keep growing |

A 10-person company at $25 per person is **$250 a month**, and 40 companies is about **$10,000 a month**.

**How payment is checked, with no cloud:** each company gets an **activation key** that says how many seats and
until what date. Roxxe checks it on the computer itself; a new key arrives when they pay for the next period. No
internet connection is needed for Roxxe to work.

## Build order

**Phase 1: ready for 2–3 pilot businesses**
1. Business mode, with the feature switches in Settings
2. First-run setup: owner or employee, company name, join code, employee name and role
3. Academy as the home screen, with the AI License built in
4. Control Center over the office Wi-Fi, plus the license file for remote staff
5. Signed licenses and renewal reminders

**Phase 2: worth paying for every month**
6. Company knowledge folder
7. Level 2 lessons by role
8. Shared team prompt library

**Phase 3: ready to sell widely**
9. Activation keys and seats
10. Insights (time saved)
11. A proper signed installer (needed anyway: TODO.md notes the app's signing problem)
12. Level 3 Instructor

## Honest risks

- **Windows.** Most small-business staff use Windows PCs. Roxxe today is built and tested for Mac. Either the first
  customers are Mac offices, or Windows support becomes a big job in Phase 2–3. **This is the biggest risk.**
- **Older computers.** Roxxe's AI needs about 16 GB of memory to run well. Many office PCs have 8 GB. Options: a
  lighter "training only" mode, or selling a small preset Roxxe computer for the office.
- **Grading by a small AI is generous.** The live test showed this; it's now held back by plain rules, but scores
  should be treated as "trained", not "expert".
- **Support.** Software installed on every desk means support calls. Build that into the price.

## Questions for the owner

1. **Name:** keep "Roxxe" for the business product, or call it something like "Roxxe Academy" or "Roxxe for Business"?
2. **Windows:** start with Mac-only pilot businesses, or make Windows a priority?
3. **The work/hidden list above:** anything you'd move?
4. **Phase 1 order:** start with Business mode + setup (the app looks like a business product), or the Control Center
   (the part owners pay for)?
