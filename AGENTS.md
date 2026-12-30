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
4. Open the panel: Window > New Window from Panel > Plugins > Multi Lyrics. Avoid adding it to the main window from the Panels menu: that made rox 2.5.2 close on Windows.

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
| A service fails | Try later, or turn it off in **Order of the services...**. |

## Working on the code

Only Python's standard library is used. Run `python -B -m unittest discover -s tests` (needs ffmpeg) and `python tools/build.py`, and commit the new `dist/multi-lyrics.roxp`.
