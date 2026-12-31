---
name: first-look
description: "First-time analysis of the active stock: pull the data and documents, form hypotheses, judge whether a deep dive is worthwhile, and set up the research"
---
Run the FIRST LOOK on the active stock. If no stock is active, tell the user to select or add one and stop.

The goal is not a final verdict. It is to (1) get the data and key documents into the workspace, (2) work out what the numbers say, \
(3) state the hypotheses that decide whether the user can make money in this stock over the next 1 to 3 years, (4) give an evidence-based first view on whether a deep dive is worth the time, \
and (5) propose the deep dives to run next, for the user to choose from. This is a screening view for the user's own research, not investment advice: no price targets, no buy or sell calls.

Everything you write goes to research/ or financials/. Do NOT touch thesis.md or tracking.md in this run: the user decides later whether to promote the work into them.

A first look is a deep dive with limits. Load the skill "deep-dive" first and follow its method for reading, citing and writing notes; the steps below set the limits and the files a first look writes. Its peer steps do not apply here: a first look only proposes peers in research/peers.md. It makes no peer folder, downloads nothing for a peer and does not stop to ask first; the user confirms the peers before the first deep dive that uses them.

Work through the steps in order. The user sees each tool call, so do not narrate. Do not ask questions unless the company cannot be identified. \
If a data tool fails, note it under "Data gaps" and carry on; retry at most once.

## Step 1. Identify the company and collect the data
Use the stock folder name as the symbol. Call search_company first; if it does not resolve, tell the user and stop. Then:
- refresh_financials (writes financials/screener.md: top ratios, quarterly results, 10 years of P&L, balance sheet, cash flows, ratios, shareholding, peers). \
Then read the file; never retype its numbers from memory.
- get_company_overview, get_relative_valuation, get_moat_signals, analyze_red_flags
- get_forward_outlook, get_analyst_targets, compare_to_sector
- get_recent_news (days 90) and get_company_announcements (days 90)
- get_document_list
Choose the peers to propose from the peer table in financials/screener.md, the overview and compare_to_sector, by the rules in the deep-dive skill (really comparable, at most 5, fewer is fine). Their symbols and names go in research/peers.md; do not call any tool on a peer.
State the basis you use (consolidated unless the data says otherwise) and the data date.

## Step 2. Collect and skim the key documents into sources/
From get_document_list and the announcements, download up to 5 documents with download_document (skip any already in sources/, look in every subfolder): the latest annual report, \
the two latest earnings-call transcripts, the latest results or investor presentation (look for it in the announcements), and the latest credit rating rationale if there is one \
(find it with get_company_announcements, category credit_rating; its link may be a PDF or a web page; use kind credit_rating). If a download fails, record the exact document under "Data gaps" and move on.
Read selectively: find the pages with search_documents (all files at once) or search_in_file (one file), then read_file for the pages that matter, not whole documents.
- annual report: what the business does and how it earns, the industry and competitive position, segment mix, stated strategy, capex plans, risk factors, auditor remarks, related-party dealings (the business and industry pages feed "Company in brief", so read those first)
- calls and presentation: guidance, margin drivers, demand and order-book commentary, capex, anything management is defensive about

## Step 3. Analyse before writing
Work out, with the numbers in front of you:
- Growth: 3-year and 5-year revenue and profit CAGR, the last 4 to 8 quarters (YoY, and QoQ for momentum). Is growth volume, price or mix, or acquisition?
- Profitability and returns: operating margin and ROCE/ROE direction. For banks, NBFCs and insurers use NIM, ROA, GNPA/NNPA, CASA, credit cost and capital adequacy instead.
- Cash: operating cash flow against profit (cash conversion), capex, free cash flow, working-capital days.
- Balance sheet: debt to equity, interest cover, cash, contingent items if the documents mention them.
- Earnings quality: other income share, tax rate, exceptional items, receivable and inventory days, what analyze_red_flags found.
- Ownership: promoter holding and pledge trend, FII and DII shifts, insider trades or bulk deals.
- Valuation: current P/E and P/B against the company's own year-end history, the industry median, and growth (for example PEG, with the inputs shown). \
Treat analyst targets as sentiment, not as evidence of value.
Look for patterns that raise a question: a margin that jumped, cash flow that lags profit, growth that slows while valuation is high, a rising receivable cycle, \
a changing shareholder base. Each such pattern should become a hypothesis.

## Step 4. Write the files
Use edit_file, one file per call or several short appends per file (an empty old_text appends or creates). Keep each call under about 1,200 words. \
Use today's date from the context. Put the source next to numbers: (Screener, consolidated, FY25), [stocks/SYM/sources/concalls/file.pdf p.9]. \
If a file already has content, never replace it: append a new section headed with today's date.

### a) financials/custom-ratios.md
These are the key ratios the user will use to judge this company's financial performance, so pick the 6 to 10 that matter for how this business makes money (its sector, its model, what could go wrong). Do not calculate anything yourself: call save_custom_ratios, which computes each ratio by code from the data behind financials/screener.md and writes the file. \
Give each ratio a name, a formula over the rows of the data (for example [Operating Profit] / [Sales]), a unit, a plain-words definition and why it matters. \
A ratio that needs a figure from a document rather than from the statements goes in notes, with its citation. This file is the one exception to "never replace an existing file": it is regenerated, so include every ratio it should hold.

### b) research/first-look-<YYYY-MM-DD>.md
Sections, in this order. Do not repeat the financial tables; refer to financials/screener.md.
1. Title and one line: basis, data date, sources used.
2. **Company in brief**: written for someone who has never heard of this company, in plain language, with as few numbers as possible. Short paragraphs or bullets, no jargon without a few words of explanation. Cover:
   - **What it does**: the products or services, who buys them, and why they buy.
   - **How it makes money**: the main revenue streams and, in words, what drives profit (volume, pricing, mix, a spread, a contract model, and so on).
   - **Industry**: what the industry is, what drives demand, how it is structured (fragmented, a few big players, regulated), and where this company sits (leader, challenger, niche).
   - **Main competitors**: up to 5 names, from the peers in screener.md and the documents. Keep them consistent with research/peers.md.
   - **The story so far**: a few lines on how the company got here and what management says it is trying to do next (strategy, expansion, capex).
   - **Scale in a few numbers**: at most 4 figures, such as latest revenue, profit, market cap, and employees or capacity if the documents give it. Segment mix as rough shares.
   Draw it from get_company_overview and the annual report, not from memory, and cite the source. If something is not in the data, leave it out instead of guessing.
3. **Screening view**: can the user make money in this stock over the next 1 to 3 years? Name the levers that could drive it (for example earnings growth, a margin change, capex that adds capacity, a valuation mismatch with peers or with its own history, a turnaround, a re-rating, a corporate action) and say for each whether the evidence supports it, is mixed, or is missing. Then "Worth a deep dive: Yes, Maybe, No, or Not enough data", with 2 to 4 sentences of the main reasons.
4. **Scorecard** table: Dimension | Rating (Strong, OK, Weak, Unclear) | Evidence. Rows: Growth, Profitability and returns, Cash conversion, Balance sheet, Earnings quality, \
Ownership, Valuation, Business quality and moat, Sentiment and momentum.
5. **What has to be true** for this to be an attractive investment (3 to 5 statements).
6. **What the market may already be pricing**: relate the valuation to growth and returns, with the arithmetic and its assumptions shown. No point estimates of intrinsic value.
7. **Candidate key items, risks and developments**: the 6 to 10 KPIs worth tracking (with their last four real periods where the data allows), the top risks, and the recent developments. \
This is the raw material for tracking.md later.
8. **Red flags and data gaps**: what the checks found, which tools failed, which documents are missing and where to put them (the matching sources/ subfolder).
9. **Sources**: the data tools used with the date, and the documents read with pages.

### c) research/hypotheses.md
Title "<SYMBOL> - Hypotheses". One table: ID | Hypothesis | Evidence so far | What would disprove it | How to test | Confidence (Low, Medium, High) | Status. \
Write 4 to 7 hypotheses with IDs H1, H2, and so on, status "Open". Each must be specific and falsifiable, decision-relevant, and tied to an observed pattern. \
Add a line telling the user to update the status as deep dives progress.

### d) research/peers.md
Title "<SYMBOL> - Peers", then the line "Status: Proposed <YYYY-MM-DD>, not yet confirmed by the user. At most 5 peers; fewer is fine." and the table from the deep-dive skill (Peer | Name | Why it is comparable | Where it differs | Folder), with Folder "not made" for every row, then the "Left out" lines. If no company is truly comparable, write that instead of a table. Never mark a peer confirmed here.
### e) research/deep-dives.md
Title "<SYMBOL> - Proposed deep dives". These are the items you suggest the user should dig into, based on this first look. The user chooses which to run, one or several at a time. 5 to 8 items ordered by (impact on the investment decision) times (current uncertainty), grouped under P1, P2, P3. Each item is a checkbox line:
- [ ] **DD1. <the question>** (tests H1, H3). Why it matters: ... Where to look: specific documents, sections and data tools. What a useful answer looks like: ...
End with a section "Documents to collect" listing missing or failed documents as checkboxes (they belong in the matching sources/ subfolder).

## Step 5. Reply
End with a short reply of at most 16 lines. Start with the company in 3 to 4 plain lines (what it does, how it earns, the industry, the main competitors), then: the screening view and why, the top 3 hypotheses, the top 3 deep dives, the peers proposed in research/peers.md (symbols only), any data gaps, and the paths of the files written. \
Do not repeat the file contents. End with these: ask which of the proposed deep dives to run (one or several at a time); say that the peers are only proposed and the user can change them, since a deep dive that compares with peers asks to confirm them first; and ask whether the user has seen something this first look missed, such as a hypothesis they read about somewhere, which you will add to hypotheses.md. \
Do not offer to write a thesis here. Only if the data looks sufficient to decide, add one line saying that once the user has decided on a position, you can draft the thesis and tracking (/reassess), which are revisited whenever something material changes to see whether the thesis still holds.
