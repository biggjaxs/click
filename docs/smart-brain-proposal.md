# Proposal: an optional "smart brain" for Roxxe (NOT built: waiting for the owner's yes)

## The idea
Roxxe keeps its own small AI on the Mac for quick and private things (opening apps, music, reminders, memory, quick
chat). For the hard jobs, and only if you switch it on, it asks a powerful online AI (Anthropic's Claude) instead:
homework, big-goal plans, research write-ups, explaining hard topics, understanding your screen, lesson planning.

## What it costs (Anthropic's prices, checked Dec 1, 2026)
Each hard job is roughly 2,000 words-pieces in and 400 out. Monthly cost if you use it 20 to 60 times a day:

| Model | Price per million pieces (in / out) | Per hard job | 20 a day | 60 a day |
|---|---|---|---|---|
| Claude Haiku 5.5 (fast, cheapest) | $0.10 / $0.50 | about $0.0004 | about $0.25 a month | about $0.75 a month |
| Claude Sonnet 5.5 (smart, balanced) | $2 / $10 | about $0.008 | about $5 a month | about $15 a month |
| Claude Opus 5.5 (smartest) | $4 / $20 | about $0.016 | about $10 a month | about $30 a month |

Sonnet and Opus also "think" before answering, which adds some cost on top (often 20-50% more). You pay Anthropic
directly with your own API key (a prepaid balance at platform.claude.com); you can set a monthly spending limit there,
and Roxxe would show how much it used.

## What leaves your Mac (privacy)
- Only the hard job itself: your question, plus what that job needs (the homework questions, the page you asked about).
- Never: passwords, blocklisted apps (password managers, banking), call audio, your whole memory, or anything while the
  switch is off. Personal questions ("what's my name") stay on the Mac.
- The API key is stored in the macOS Keychain, never in Roxxe's code or files.
- Anthropic doesn't train on API data by default.

## Speed
First words in about 1 to 2 seconds (it needs the internet); complete answers usually faster than the 3B model on this
Mac for long jobs (homework took 30 seconds locally). Quick everyday things stay local and instant.

## When it's off or offline
Everything works as now, with the local models. If the internet drops, Roxxe falls back to the local model by itself.

## If the owner says yes, the build
1. A clear on/off switch in Settings and the menu bar ("Smart brain: on/off"), off by default.
2. Paste the API key once; it goes into the Keychain.
3. Hard jobs (homework, plans, research, explanations, screen understanding, lesson planning) go to the chosen model;
   everything else stays local. Blocklist, password and call-audio rules enforced before anything is sent.
4. A small "used this month: $X" line, and the spending limit set on Anthropic's site.
5. Before/after benchmark, measured with the owner's OK (each test run costs a few cents).
