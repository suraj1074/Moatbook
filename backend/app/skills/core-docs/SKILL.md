---
name: core-docs
description: "Formats and rules for thesis.md and tracking.md. Load before drafting or changing either."
user-invocable: false
---
These are guidance for you, not rules a program checks. The user approves your assessment in chat before you write, then sees the diff of what you wrote, so write both documents carefully and complete.

# Who writes what
You write the whole of BOTH documents with write_file every time (never edit_file, never a fragment, even if one document barely changes), including the version line, the dates and the change log. Today's date is in the context. Never write a fragment: each document must be complete, because the always-loaded copy is replaced as a whole.

# thesis.md
Short and crisp. Aim for at most 1,000 words in total. Because it is loaded into every conversation, every sentence should earn its place.

```
# <SYMBOL> - Thesis

Version: v1 · Last updated: 2026-12-27

Company: <full name>

## Thesis
2 to 4 sentences: what we believe and why the market may be wrong.

## Why it could work
3 to 5 bullets: the driver, the evidence, the source.

## What could go wrong
3 to 5 bullets, one line each. The full register is in tracking.md.

## Valuation view
What the price implies against what we believe, in 2 to 4 lines.

## What would change my mind
Measurable triggers, for example "wire and cable segment margin below 9% in H2FY27".

## Change log
| Date | Change | Source |
|------|--------|--------|
| 2026-12-27 | what changed and why, in a line | Q2FY27 call p.6 |
```
- Keep every earlier Change log row and add one for this update. Set "Last updated" to today.
- Fill every section. Do not leave placeholders. Keep the user's own views and wording where they exist; do not invent conclusions the evidence does not support, and say what is unconfirmed.
- New version: only when the thesis itself may no longer be right, and only with the user's approval. Bump the version number, add the line "Supersedes: v<N-1>. <one-line reason>" under the Version line, and say what changed in the change log. The old text is not kept, so the change log is the record.

# tracking.md
Also short: it is loaded every time. Aim for at most 12 key items, 8 risks and 8 developments.

```
# <SYMBOL> - Tracking

Last reviewed: 2026-12-27

## Key items to track

### Quarterly
| Item | Q3FY26 | Q4FY26 | Q1FY27 | Q2FY27 | Watch level | Read | Source |
|------|--------|--------|--------|--------|-------------|------|--------|
| Wire and cable segment EBIT margin | 8.9% | 9.6% | 9.8% | 9.4% | Guide ~9.5%; below 9% breaks the thesis | ✓ on track | [stocks/SYM/sources/concalls/SYM-concall-Q2FY27.pdf p.5] |

### Annual
| Item | FY23 | FY24 | FY25 | FY26 | Watch level | Read | Source |
|------|------|------|------|------|-------------|------|--------|
| ROCE | 16% | 22% | 20% | 28% | Below 20% breaks the thesis | ✓ on track | [stocks/SYM/financials/screener.md] |

## Risks
| Risk | Severity | Signal to watch | Status | Source |
|------|----------|-----------------|--------|--------|
| Volume slowdown and new competition | H | Quarterly volume growth, gross margin | Open | [...] |

## Recent developments
| Date | Development | Why it matters | Thesis effect | Source |
|------|-------------|----------------|---------------|--------|
| 2026-10-29 | Q2FY27 call: volume guide cut to 14-15% | Growth is mostly price | challenges | [...] |
```
Key items:
- One row per item. The columns are the last four REAL periods, oldest to newest, with the actual labels in the header (Q3FY26 ... Q2FY27, FY23 ... FY26). Group items by cadence into a Quarterly table and an Annual table. An item that does not fit (half-yearly, or a period-end figure) goes in the closest table with the period in the cell, for example "360 (Mar-24)", or in a third small table with its own real period headers.
- When new data arrives, roll the whole table forward: shift every row and change the headers together. Write n/a where a period has no data. Do not add a new row for a new period.
- Watch level says what matters: guidance, a threshold, what breaks the thesis. Read starts with ✓ (on track), ⚠ (watch) or ✗ (off track) and a few words.
- Take figures from financials/screener.md or cite the document. Never from memory.

Risks: Severity is H, M or L. Status is Open, Watching or Closed.

Developments: newest first, dated YYYY-MM-DD. Thesis effect is supports, neutral or challenges. If there are more than 8, append the oldest to research/developments-log.md with edit_file (a table with the same columns; create it if missing) in the same turn, and leave them out of tracking.md.

# Consolidate, do not accumulate
Before adding a key item, risk or development, read the existing rows. If one already says the same thing, update that row (new values, new status, new evidence) and do not add a second. Merge overlapping risks. A development that continues an earlier one (a competitor's entry progressing, for example) updates that row. Stay within the sizes above by merging, not by dropping what matters. In your assessment, say which rows you updated or merged and why any new row is not a duplicate.

# Sources
Cite as [stocks/SYM/sources/<type>/file.pdf p.N] so the links work. Do not put the | character inside a table cell.
