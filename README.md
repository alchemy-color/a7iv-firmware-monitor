# α7 IV firmware monitor

A daily watch on public custom firmware projects for the Sony α7 IV (ILCE-7M4): releases, new issues, new projects and Sony's official firmware. It also compares features and gives each project a safety rating.

**Custom firmware can brick your camera and may void its warranty.** This project hosts no firmware or tools. It isn't affiliated with Sony or with any project it lists.

## How it works
- `check.py` reads GitHub and Sony's support page, and compares them with the last run.
- `dashboard.py` builds `index.html`.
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
