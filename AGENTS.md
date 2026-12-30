# Installing Multi Lyrics (guide for AI agents)

Follow these steps to install the plugin for your user. Talk to them in their language.

## Before you start

- This plugin runs unconfined: it has the user's own file and network access. Tell the user before installing. The source is in `plugin/`; read it if they want a review.
- **The user switches the plugin on, not you.** rox asks a person to approve each version. Never edit `session.json` or `accounts.json` to get past that.
- Don't search a music folder, or change files in it, unless the user asks.

## 1. Check the requirements

- rox 2.5 or newer. On Windows it is usually `%LOCALAPPDATA%\Programs\rox\rox.exe`.
- Python 3.9 or newer: `python --version` on Windows, `python3 --version` elsewhere. No packages are needed. If it's missing, ask the user before installing it.

## 2. Download and check the package

Windows (PowerShell):

```powershell
Invoke-WebRequest "https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/dist/multi-lyrics.roxp" -OutFile "$env:TEMP\multi-lyrics.roxp"
& "$env:LOCALAPPDATA\Programs\rox\rox.exe" --check "$env:TEMP\multi-lyrics.roxp"
```

Linux or macOS:

```sh
curl -L -o /tmp/multi-lyrics.roxp "https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/dist/multi-lyrics.roxp"
rox --check /tmp/multi-lyrics.roxp
```

Go on only if the answer has `"ok": true` and `"id": "multi-lyrics"`.

## 3. Install it

On Windows, copy it into rox's plugins folder:

```powershell
New-Item -ItemType Directory -Force "$env:APPDATA\rox\plugins" | Out-Null
Copy-Item "$env:TEMP\multi-lyrics.roxp" "$env:APPDATA\rox\plugins\multi-lyrics.roxp" -Force
```

Some desktop apps see a private copy of `%APPDATA%`. If the plugin doesn't show up in rox, have the user run the copy in their own terminal.

On Linux or macOS, or if the copy fails, ask the user to open Settings > Plugins in rox, press Install and pick the downloaded file.

## 4. Ask the user to switch it on

1. In rox: Settings > Plugins, turn on **Enable Plugins**.
2. Switch on **Multi Lyrics** and confirm the card.
3. Turn on its **Lyrics** switch, so its results show in Find Lyrics.
4. In Settings > Providers, under Lyrics, turn on **Look Up When a Track Starts**. Without it rox's Lyrics panel says "No lyrics" for songs played from Multi Lyrics, even with a `.lrc` beside them. Tell the user that rox then also looks up lyrics by itself for library songs without any.
5. Open the panel: Window > New Window from Panel > Plugins > Multi Lyrics. Avoid adding it to the main window from the Panels menu: that made rox 2.5.2 close on Windows.

### Optional: put the panel in a tab

Only if the user wants it beside Library and Playlists. It edits rox's saved layout, so ask first, and have the user close rox: it writes that file when it closes. The script keeps a copy of the old layout.

```python
import json, os, shutil, time
path = os.path.join(os.environ["APPDATA"], "rox", "workspace.json")  # Windows
layout = json.load(open(path, encoding="utf-8"))
tab = {"panel_name": "source browser", "children": [],
       "info": {"panel": {"source": "plugin:multi-lyrics", "home": True, "notice": False}}}

def tabs(o):
    """The tab group that holds the library."""
    if isinstance(o, dict):
        kids = o.get("children") or []
        if o.get("panel_name") == "TabPanel" and any(k.get("panel_name") == "library" for k in kids):
            return kids
        o = list(o.values())
    for x in o if isinstance(o, list) else []:
        if (found := tabs(x)) is not None:
            return found

group = tabs(layout)
if group is None or "plugin:multi-lyrics" in json.dumps(group):
    print("nothing to change")
else:
    shutil.copy2(path, path + time.strftime(".before-multi-lyrics-%H%M%S"))
    group.append(tab)
    json.dump(layout, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("tab added")
```

If rox doesn't open well afterwards, put the copy back.

## 5. Check that it works

- rox's log should say `Multi Lyrics <version> up`. On Windows it is `%APPDATA%\rox\logs\rox.log`.
- Ask the user to right-click an empty part of the panel and pick **Test the services**. Each service should say it works.

## Updating

Repeat steps 2 and 3. rox switches the plugin off because its files changed, and the user switches it on again.

## If something fails

| What happens | What to do |
| --- | --- |
| The plugin is listed but off | Its file changed. The user switches it on again. |
| It doesn't start | Check that Python is on the PATH, then restart rox. |
| Find Lyrics doesn't show Multi Lyrics | Turn on the plugin's Lyrics switch. |
| Another song cuts in while hearing lines | Press **Play** at the top of the lyrics to replace the queue. |
| The Lyrics panel says "No lyrics" | Turn on **Look Up When a Track Starts** in Settings > Providers and the plugin's Lyrics switch, then play the song again and wait 3 seconds. |
| A song is under Not found | Its lyrics may be on Musixmatch: see the README. |
| A service fails | Try later, or turn it off in **Order of the services...**. |

## Working on the code

Only Python's standard library is used. Run `python -B -m unittest discover -s tests` (needs ffmpeg) and `python tools/build.py`, and commit the new `dist/multi-lyrics.roxp`.
