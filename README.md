# Familiar

Familiar is a local project dashboard. Your work lives in markdown files on this computer. A small Python server shows today’s focus, and when you open the dashboard it can write a short brief with Claude.

## Install

There are two ways to start Familiar. Use one of them.

### Wizard Install

This path does not use the terminal.

1. Install Python 3 from [python.org/downloads](https://www.python.org/downloads/) if it is not already on this computer.
2. Download this project as a ZIP from GitHub and unzip it.
3. Double-click `start.command` on a Mac, `start.bat` on Windows, or `start.sh` on Linux.
4. Leave that window open. Familiar should open in the browser. If the key or monthly cap is missing, the first-run setup will ask for them.

### Manual Install

This path uses the terminal.

You need Python 3, and Git if you clone the repo. A Claude Developer API key from [console.anthropic.com](https://console.anthropic.com) is required for the brief. A Claude.ai login is not enough.

```bash
git clone https://github.com/angelataylorllc/familiar-public.git
cd familiar-public
python3 -m pip install -r requirements.txt
python3 server/app.py
```

Then open [http://127.0.0.1:8765](http://127.0.0.1:8765).

The sample projects are sketchbook, songwriting, post bank, and learn piano. You can try the dashboard with those before you add your own work.

## First-run setup

After either install, Familiar asks for:

1. The Developer API key
2. A monthly cap. `$5` is enough for a typical month of briefs.
3. A first project

For the project, name it and pick the kind of work. Then either:

- **make prompt for AI** — copy the prompt into your own AI chat, paste the reply back, click **preview projects**, then **save projects**
- **add manually** — write one first task yourself

You can skip the project and add one later.

Familiar stores the key and the cap in a local `.env` file. That file stays on this computer. The brief runs only when both are saved, and only while this month’s spend is under the cap.

## Add or delete a project

On the home page, **+ NEW PROJECT** opens the same project step as first-run setup.

To remove a project, open its page, click **delete project**, then **yes, delete**. That deletes the project folder, including extra pages and session notes.

The gear on the home page opens settings, where you can change the key or the cap.

## Open it each day

Leave the server running and open the home page. Familiar ranks today’s three tasks, then writes the brief. The first open of the day can take a few seconds while Claude answers. Later opens reuse that day’s brief.

The dashboard writes files on this computer. It does not pull, commit, or push.

## Where the files are

- `projects/<name>/project.md` — one project, with milestones and tasks
- `projects/<name>/sessions/` — optional notes, one file per day
- `portfolio.md` — the current phase
- `days/` — today’s focus list
- `agent-output/briefs/` — the brief

Task lines are described in [FORMAT.md](FORMAT.md).

## Obsidian (optional)

Obsidian is a free markdown editor. Familiar does not need it. If you want to read and edit the notes in Obsidian:

1. Download Obsidian from [obsidian.md](https://obsidian.md).
2. Install it and open it.
3. Choose **Open folder as vault**, then pick the Familiar folder, the same folder that holds `projects/` and this README.
4. Use Obsidian to read and edit the markdown notes. Check tasks off in the Familiar dashboard, so each finished task gets a `done=` time.

No plugins are required for that.

## Buy me a coffee

If Familiar is useful, you can [buy me a coffee](https://paypal.me/djdessert).
