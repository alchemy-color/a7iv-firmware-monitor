# α7 IV firmware monitor

A daily watch on public custom firmware projects for the Sony α7 IV (ILCE-7M4): releases, new issues, new projects and Sony's official firmware. It also compares features and gives each project a safety rating.

**[Open the monitor](https://alchemy-color.github.io/a7iv-firmware-monitor/)**

**Custom firmware can brick your camera and void its warranty.** Information only, use at your own risk. See the [disclaimer](#disclaimer).

## How it works
- `check.py` reads GitHub and Sony's support page, and compares them with the last run.
- `dashboard.py` builds `index.html`, using the styles in `page.css`.
- `projects.json` holds the features and safety ratings. They are judgements written with Claude from public docs and reports, not test results or a guarantee. The daily check doesn't change them.
- `.github/workflows/daily.yml` runs the check each day and publishes the page with GitHub Pages.

Titles are shown as their authors wrote them, so some are in Chinese.

## Run it yourself
You need Python 3.12 or later and the GitHub CLI, signed in.

```bash
python3 check.py
```

```bash
python3 check.py --done
```

The first command shows what is new. The second saves it and rebuilds the page.

## Corrections
Open an issue with a link to a public source.

## Updates
GitHub is set to check for news, bugs and possible bricking reports several times a day. Major announcements are recognized by their wording, so some may be missed. User reports up to 30 December 2026 were read and summarised in `timeline.json`; newer ones are sorted by wording and marked "not reviewed". New α7 IV projects appear in News first and join the table after a manual review. The Brief (`briefs.json`, `evidence.json`, `intel.json`) is written by AI from public sources, usually once a day, and is not checked by a person first. Ratings and features are updated by hand.

## Disclaimer
Information only, not advice or a recommendation. Provided as is, without warranty, and may be wrong or out of date. Ratings are AI-assisted opinions, not test results. Anything you install is at your own risk. As far as the law allows, the maintainer accepts no liability for any loss or damage, including bricked cameras. Not affiliated with Sony or any listed project. Trademarks belong to their owners.
