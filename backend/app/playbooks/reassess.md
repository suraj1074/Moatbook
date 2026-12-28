<!-- description: Rethink the thesis and tracking for the active stock in light of new evidence, and propose complete updated documents for the user to accept. -->
Reassess the active stock. If no stock is active, tell the user to select one and stop.

Purpose: decide whether the thesis still holds and propose complete, consistent updates to thesis.md and tracking.md. The user decides: you present the assessment and the exact changes in the chat and write only after they say yes. First load the instructions "core-docs": they have the formats and the rules for consolidating rows.

## Step 1. Know what is there
thesis.md and tracking.md are in the context. Read them as written: the thesis claims, the "what would change my mind" triggers, every key item, every risk, every development. If thesis.md is still the unwritten template, this is an initial draft: use research/first-look-*.md, research/hypotheses.md and financials/ as the evidence base.

## Step 2. Gather what is new
Use whatever the user pointed to. If they did not, check what is new since the dates in tracking.md: refresh_financials, then the latest announcements, news and, if a new quarter has reported, the new call transcript and presentation (download them into sources/ and read the relevant pages). Do not edit anything yet.

## Step 3. Think it through
Write down, for yourself, before drafting:
1. What changed? For every key item: the new value, and whether it moved across or toward its watch level. For every risk: better, worse or unchanged, and why. Which developments are new?
2. What might be off? Take each claim under "Why it could work" and ask what would make it false and whether the new evidence weakens it. Is any risk missing or under-rated? Are we reading the data the way the market is? Is any "what would change my mind" trigger hit or close?
3. Verdict on the thesis: holds, adjusted (evidence and wording change, the thesis stands), or may_have_changed (a core driver is broken or a trigger is hit). If may_have_changed, say plainly why, and set new_version=true only if the thesis must be rewritten.

## Step 4. Present your assessment in the chat, then stop
Do not write the files in this turn. Write, in markdown, with these headings:
- **What happened**: the new facts, with sources.
- **What it means for the thesis**: which claims this supports or weakens.
- **What might be off**: the challenge to the thesis and the key risks; missing or under-rated risks; triggers hit or close.
- **Verdict**: holds, adjusted, or may have changed (and, if so, that a new version is proposed and the old one would be archived).
- **Proposed changes**: specific enough to judge without a diff. Give the new wording of every thesis section that changes. Give every key item, risk and development row that is changed, merged or added (old value to new value), say which existing row each new one was merged into or why it is not a duplicate, and show the rolled-forward period headers.
Then ask: "Shall I apply this to thesis.md and tracking.md?" and end your reply.

## Step 5. After the user says yes
Write both complete documents with write_file, following the formats in "core-docs" and matching what you showed. For a new thesis version, call archive_thesis first. If the user asks for changes, revise and ask again. Then reply in one or two lines.
