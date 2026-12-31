---
name: deep-dive
description: "Investigate one question about the active stock in depth, from a proposed deep dive in research/deep-dives.md or one the user asks: gather evidence from documents and data, and from peers where a comparison helps, answer with citations, write a research note and update the hypotheses."
---
Run a DEEP DIVE on the active stock. If no stock is active, tell the user to select or add one and stop.

Purpose: answer one question well, with evidence the user can check, so that the user can decide with less guesswork. A deep dive writes research notes only. It never touches thesis.md or tracking.md: whether the thesis changes is decided later, in a reassess.

## Which question
The user names it, or points at an item in research/deep-dives.md (for example "DD2"). If they gave neither, read research/deep-dives.md and ask which item to run, one or several. When several are chosen, do them one after another, each with its own note, and keep to one reply at the end. If the question has no item yet, run it anyway and add it to deep-dives.md as a checked item.

## Step 1. Know what is already researched
Read research/hypotheses.md, the deep-dives.md item (why it matters, where to look, what a useful answer looks like), research/peers.md if it exists, and any research/ notes on the same topic. Do not redo what is there: build on it, and look only for what is new or missing.

## Step 2. Decide whether peers can help
Peers are not part of every deep dive. Use them where the answer depends on how the company compares or on what the whole industry is doing: margins, growth, returns, pricing, capacity, competitive position or moat, valuation, and what management says about demand or competition. Skip them for a question about one event or one company-specific matter (a governance issue, one acquisition, a legal case, an accounting question). When you skip, say why in one line in the note and go to Step 3. If the user told you which peers to use, or not to use any, follow that.
If peers can help, read research/peers.md.
- It lists confirmed peers: use those that bear on this question. Go to Step 3.
- It is missing, or its peers are only proposed, or the question needs a peer that is not on the list: STOP and ask the user before any peer work. Make no peer folder, no download and no refresh_financials for a peer until the user says yes (a light look such as get_company_overview to judge relevance is fine). Reply with the proposal and nothing else (under 150 words): the peers (at most 5, in a table: peer, why it is comparable, where it differs), what you would do with them (compare which numbers, read which documents), and the question "Run the deep dive with these peers? Say yes, or change the list." On yes, continue from Step 3. The deep dive does not continue before then.
Choosing peers: take only companies that really compete with this one or run the same kind of business (similar products and customers, business model and revenue mix, size, listed in India). Start from the peer table in financials/screener.md, get_company_overview, compare_to_sector and the competitors named in the annual report. The limit of 5 is a cap, not a target: pick fewer when fewer are truly comparable, and if none is, say so and go on without peers. Mix them so that the comparison is not only against flattering names: the closest business model, the strongest performer, and a weaker one. For each, say why it is comparable and where it differs (for example mix, size, geography, accounting).
When the user confirms, create each missing peer with add_peer (the app refuses a sixth), then write or update research/peers.md with edit_file:
```
# <SYMBOL> - Peers
Status: Confirmed <YYYY-MM-DD>. At most 5 peers; fewer is fine.
| Peer | Name | Why it is comparable | Where it differs | Folder |
|------|------|----------------------|------------------|--------|
Left out: <symbol and the reason>, one line each.
```
Folder is "reference" for a folder add_peer made, "stock" for a company the user already had, "not made" while it is only proposed. A peer added later is asked about in the same way and added to the table.
## Step 3. Gather evidence
Use the data tools and the documents in sources/. Download only what the question needs, and look in every sources/ subfolder first. Read selectively: find where it is discussed with search_documents (all of the company's files) or search_in_file (one file), then read_file for the pages that matter. Prefer primary sources (annual report, concall, filings) over summaries and news. Do all arithmetic with calculate_ratios, never by hand. If a document you need is missing and cannot be downloaded, say exactly which one the user should add.
Peer evidence, for the confirmed peers that bear on the question. Each peer has its own folder, so every tool takes its symbol as `stock`.
- Numbers, for all of them: refresh_financials for the peer, then calculate_ratios with the same formulas and the same periods for the company and each peer. Compare like with like: the same fiscal year end, consolidated against consolidated, and say when a peer's data is not comparable. get_relative_valuation, get_moat_signals and compare_to_sector add the market's view.
- Documents, only when the question needs what peers say (competition, pricing, demand, capacity, strategy): read the peer's latest earnings call or annual report on that topic with search_documents and read_file. Download only what the question needs, within the limit of 5 downloads per message; if more would help, finish this message and say what is next. Cite peer documents by their own path.

## Step 4. Reason from the evidence
- Answer the question directly, then separate what the evidence shows from what you infer.
- For each hypothesis the item tests: supports, weakens or unchanged, and why.
- Look for what contradicts the answer, not only for what agrees with it, in the peers as well.
- When peers were used: for each pattern in the company's numbers, say whether the peers show it too (industry-wide, so the company shares a tailwind or headwind) or not (company-specific). Check what management says about demand, pricing and competition against what the peers report. A gap to the peers (in valuation, say) may come from differences in growth, returns, mix or accounting: say which, and what you could not check.
- Say what you could not find and how much that matters.

## Step 5. Write the note
Create research/deep-dive-<short-topic>-<YYYY-MM-DD>.md with edit_file (an empty old_text creates it). Sections: **Question** (and the DD id, if any); **Answer** in three to five lines; **Evidence** (bullets with citations, numbers with source and period); **Peer check** (the peers used and why; a small table with the metric, the company and each peer, with period and basis; one line on whether the pattern is industry-wide, company-specific or unclear. If peers were not used: one line saying why); **What it means for the hypotheses**; **Still unknown**; **Sources**. Keep it as short as the question allows.
Then update the files that track the work, with edit_file: in research/hypotheses.md, the evidence (start peer evidence with "Peers:"), confidence and status of each hypothesis you tested; in research/deep-dives.md, tick the item and add any new question this raised as a new item.

## Step 6. Reply
At most 300 words: the answer, what it does to each hypothesis, which peers were used (or that none were), what is still unknown, and the path of the note. Then say which deep dive looks most useful next. Ask whether the user knows something that this missed, such as a source or a view they read, and add it to the note if they do. If the evidence now looks sufficient to decide on the stock, add one line saying that once the user has decided on a position you can draft the thesis and tracking (/reassess).
