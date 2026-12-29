# α7 IV firmware monitor

A daily watch on public custom firmware projects for the Sony α7 IV (ILCE-7M4): releases, new issues, new projects and Sony's official firmware. It also compares features and gives each project a safety rating.

**[Open the monitor](https://alchemy-color.github.io/a7iv-firmware-monitor/)**

**Custom firmware can brick your camera and may void its warranty.** Information only, with no warranty. Anything you install is at your own risk. See the [disclaimer](#disclaimer).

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

## Disclaimer
- **Information only.** This project tracks public projects. It isn't advice, a recommendation or an invitation to install anything.
- **At your own risk.** Custom firmware and camera tools can permanently brick your camera, lose photos and settings, and void your warranty. You alone decide whether to use them, and you are responsible for the result and for following the laws and terms that apply to you.
- **No warranty.** Everything here is provided as is. It may be wrong, incomplete or out of date. Safety ratings are opinions written with AI help from public documents and reports, not test results. A high rating, or no reported problem, doesn't mean something is safe.
- **Automated content.** Bug lists and bricking alerts are picked by wording and may be mistaken. Reports come from other people and haven't been independently verified.
- **No liability.** To the fullest extent the law allows, the maintainer accepts no responsibility for any loss or damage from using this project or anything it links to. That includes bricked cameras, lost data, lost warranty and repair costs.
- **Not affiliated.** This project isn't affiliated with, endorsed by or supported by Sony or any project listed. Sony and α are trademarks of Sony Group Corporation. Other names belong to their owners and are used only to identify them.
- **Links.** No firmware or tools are hosted here. Linked sites are run by others, who are responsible for their content. Check every file and its instructions at the source.
