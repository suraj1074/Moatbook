---
name: deep-dive
description: "Investigate one question about the active stock in depth, from a proposed deep dive in research/deep-dives.md or one the user asks: gather evidence from documents and data, answer with citations, write a research note and update the hypotheses."
---
Run a DEEP DIVE on the active stock. If no stock is active, tell the user to select or add one and stop.

Purpose: answer one question well, with evidence the user can check, so that the user can decide with less guesswork. A deep dive writes research notes only. It never touches thesis.md or tracking.md: whether the thesis changes is decided later, in a reassess.

## Which question
The user names it, or points at an item in research/deep-dives.md (for example "DD2"). If they gave neither, read research/deep-dives.md and ask which item to run, one or several. When several are chosen, do them one after another, each with its own note, and keep to one reply at the end. If the question has no item yet, run it anyway and add it to deep-dives.md as a checked item.

## Step 1. Know what is already researched
Read research/hypotheses.md, the deep-dives.md item (why it matters, where to look, what a useful answer looks like) and any research/ notes on the same topic. Do not redo what is there: build on it, and look only for what is new or missing.

## Step 2. Gather evidence
Use the data tools and the documents in sources/. Download only what the question needs, and look in every sources/ subfolder first. Read selectively: find where it is discussed with search_documents (all of the company's files) or search_in_file (one file), then read_file for the pages that matter. Prefer primary sources (annual report, concall, filings) over summaries and news. Do all arithmetic with calculate_ratios, never by hand. If a document you need is missing and cannot be downloaded, say exactly which one the user should add.

## Step 3. Reason from the evidence
- Answer the question directly, then separate what the evidence shows from what you infer.
- For each hypothesis the item tests: supports, weakens or unchanged, and why.
- Look for what contradicts the answer, not only for what agrees with it.
- Say what you could not find and how much that matters.

## Step 4. Write the note
Create research/deep-dive-<short-topic>-<YYYY-MM-DD>.md with edit_file (an empty old_text creates it). Sections: **Question** (and the DD id, if any); **Answer** in three to five lines; **Evidence** (bullets with citations, numbers with source and period); **What it means for the hypotheses**; **Still unknown**; **Sources**. Keep it as short as the question allows.
Then update the files that track the work, with edit_file: in research/hypotheses.md, the evidence, confidence and status of each hypothesis you tested; in research/deep-dives.md, tick the item and add any new question this raised as a new item.

## Step 5. Reply
At most 300 words: the answer, what it does to each hypothesis, what is still unknown, and the path of the note. Then say which deep dive looks most useful next. Ask whether the user knows something that this missed, such as a source or a view they read, and add it to the note if they do. If the evidence now looks sufficient to decide on the stock, add one line saying that once the user has decided on a position you can draft the thesis and tracking (/reassess).
