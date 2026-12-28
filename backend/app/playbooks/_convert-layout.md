Convert the active stock to the current layout. This is a one-off migration. The old files have been moved into the new folders already.

First load the instructions "core-docs" for the formats. Evidence base: the old thesis, the old risk register and the old key drivers (given in the user message), research/first-look-*.md, research/hypotheses.md, research/deep-dives.md and financials/screener.md (fresh Screener data: use its quarterly and annual rows to fill the four period columns of the key-items tables).

Produce the two core documents and write them with write_file. The user has authorised this conversion by running it, so do not pause for approval. Rules:
- thesis.md: keep what the old thesis and first look actually support; carry over the user's own views and wording where they exist; do not invent new conclusions. Keep the old Change log rows and add one row for this conversion.
- tracking.md: merge the old risk register and key-driver bullets into the three tables. Key items: 6 to 12 rows with real period headers, filled from screener.md or the documents (n/a only where truly unavailable). Risks merged where they overlap. Recent developments: the most recent material items from the first look and the old notes, dated.
When both are written, reply with one line.
