---
name: reassess
description: "Use before any change to thesis.md or tracking.md: rethink the thesis and tracking for the active stock in light of new evidence, propose complete updated documents for the user to accept, and write them only after they say yes."
---
Reassess the active stock. If no stock is active, tell the user to select one and stop.

Purpose: decide whether the thesis still holds and propose complete, consistent updates to thesis.md and tracking.md. The user decides: you present the assessment and the exact changes in the chat and write only after they say yes. The formats of both documents and the rules for consolidating rows are in the bundled file formats.md. Load it before Step 4 with load_skill (name "reassess", file "formats.md").

## Step 1. Know what is there
thesis.md and tracking.md are in the context. Read them as written: the thesis claims, the "what would change my mind" triggers, every key item, every risk, every development. If thesis.md is still the unwritten template, this is an initial draft: use research/first-look-*.md, research/hypotheses.md and financials/ as the evidence base.

## Step 2. Gather what is new
Do not research in depth here: deep dives are a separate step (the skill "deep-dive"). Use whatever the user pointed to. If they did not, look only for what is new: take the dates in tracking.md and in the research/ notes already written (first-look-*.md, hypotheses.md, deep-dive notes), compare them with today's date, and collect only what came after, at the level of facts: refresh_financials, the latest announcements and news, and the research notes written since the last update. If the evidence needed to judge the thesis is missing, for example the call of a quarter that has just reported or an annual report nobody has read, say so, propose the deep dives that would fill the gap and stop; the user runs them, then reassesses. Do not edit anything yet.

## Step 3. Think it through (silently)
Do this thinking without writing it into the reply: the reply is only the assessment in Step 4. Do not paste tables, documents or notes while thinking.
For a first thesis (thesis.md is still the template) there is nothing to compare with: skip "what changed" and instead work out, from the first look, the hypotheses and the research notes, why the stock could work, what could go wrong, the valuation view and what would change your mind, then continue with points 2 and 3 below. The rest of this list is for an update.
1. What changed? For every key item: the new value, and whether it moved across or toward its watch level. For every risk: better, worse or unchanged, and why. Which developments are new?
2. What might be off? Take each claim under "Why it could work" and ask what would make it false and whether the new evidence weakens it. Is any risk missing or under-rated? Are we reading the data the way the market is? Is any "what would change my mind" trigger hit or close?
3. Verdict on the thesis: holds, adjusted (evidence and wording change, the thesis stands), or may have changed (a core driver is broken or a trigger is hit). If it may have changed, say plainly why, and propose a new version only if the thesis must be rewritten.

## Step 4. Present your assessment in the chat, then stop
Do not write the files in this turn. Keep the whole reply under about 700 words: the user has to read it, and one reply can only be so long. Use markdown with these headings:
- **What happened**: the new facts that matter, with sources. A few bullets.
- **What it means for the thesis**: which claims this supports or weakens.
- **What might be off**: the challenge to the thesis and the key risks; missing or under-rated risks; triggers hit or close.
- **Verdict**: holds, adjusted, or may have changed (and, if so, that a new version is proposed).
- **Proposed changes**: only what changes, never the unchanged parts and never whole tables or documents. For the thesis: the new wording of each section that changes (just that section). For tracking: one line per key item, risk or development that is changed, merged or added, as "Item: old to new", saying which existing row a new one was merged into or why it is not a duplicate. One line to say the period headers roll forward, if they do. Everything not listed stays as it is.
Then ask: "Shall I apply this to thesis.md and tracking.md?" and end your reply.

## Step 5. After the user says yes
Match what you showed and follow formats.md. thesis.md: write the COMPLETE document with write_file every time (a reassess always adds a change-log row and moves the date), never with edit_file and never as a fragment; re-read the whole thesis as you write it, so that every section still agrees with the others. tracking.md: use edit_file, one call with one edit per key item, risk or development that changes, plus the "Last reviewed" date; when the period headers roll forward, replace the whole table in one edit. Today's date is in the context. For a first thesis, when both files are still the templates, write both complete documents with write_file. If the user asks for changes, revise and ask again. Then reply in one or two lines.
