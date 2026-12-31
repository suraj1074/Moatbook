# Research workspace

Everything here is a plain file. Back it up, edit it in any editor, or put it under git.

```
stocks/
  <SYMBOL>/
    thesis.md            short thesis (aim for 1,000 words or less). Loaded into every chat.
    tracking.md          key items over time, risks, recent developments. Loaded into every chat.
    financials/
      screener.md        raw Screener data, written by the app (edits are overwritten on refresh)
      custom-ratios.md   company-specific ratios
    sources/             original documents, filed by type
      annual-reports/  concalls/  presentations/  announcements/  credit-ratings/  other/
    research/            the AI's rough-work folder: first look, hypotheses, deep-dive agenda and notes.
                         Anything the AI writes that is not thesis, tracking or custom ratios goes here.
```
A peer the AI compares a company with (added after you confirm it) is a folder of the same shape under `stocks/`, with no thesis or tracking. The app shows it grouped under the company. A hidden `.peer-of.json` in it records which company it supports; promote it in the app to make it a company of its own.

## Adding documents

* In the app: drag files onto the subfolder they belong in (for example `concalls/`), or use its upload icon. Files dropped on the company or on `sources/` go to `sources/other/`.
* On disk: copy files into `stocks/<SYMBOL>/sources/<type>/`, then press refresh in the app.
