# Multi Lyrics for rox

[Español](README.es.md)

A plugin for the [rox](https://github.com/zealsprince/rox) music player that finds synced lyrics in LRCLIB, NetEase, QQ Music and Kugou.

- Checks title, artist, length and version, and compares the services with each other. Only clear matches are saved by themselves. Doubtful ones are left for you to pick.
- Uses the services in the order you choose.
- Fills a whole folder with `.lrc` files, with or without subfolders. Copies of a song are looked up once.
- Never replaces a `.lrc` that has timings. One without timings is backed up first.
- Prefers the synced lyrics already inside a song. If a clear match contradicts them, you choose.
- Removes word-by-word timings by default, for players that can't read them.

![The panel's home page](docs/images/home.png)

## Install

**Using an AI agent?** Give it this: `Install this plugin by following https://github.com/diegustmh-coder/rox-multi-lyrics/blob/main/AGENTS.md`

You need rox 2.5 or newer and Python 3.9 or newer.

1. Download [`multi-lyrics.roxp`](https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/dist/multi-lyrics.roxp).
2. In rox, open Settings > Plugins, turn on Enable Plugins, press Install and pick the file.
3. Switch the plugin on, then turn on its Lyrics switch.
4. Optional: turn off LRCLIB under Settings > Providers. rox asks it on its own too, and that copy can hold word timings.

The plugin runs **unconfined**, outside rox's sandbox, because the sandbox can't save `.lrc` files beside your music. It writes only `.lrc` files in the folder you name, and its reports and backups in rox's data folder.

## Use

Open the panel from rox's menu: Window > New Window from Panel > Plugins > Multi Lyrics. In rox 2.5.2 on Windows, adding it to the main window from the Panels menu made rox close, so use the separate window there.

Right-click an empty part of the panel for its menu:

- **Find lyrics for a folder...** asks for the folder and saves a .lrc file beside each song. The Tasks window shows how it goes.
- **Order of the services...** sets which one wins, and turns off the ones you don't want.
- **Test the services**.

![The panel's menu](docs/images/menu.png)

### Find and check the lyrics of a song

1. Open **Song playing now** (Windows only), type a name in **Search**, or open a folder. Then open the song.
2. Each service's lyrics are listed with their length and why they fit or not.

   ![The lyrics found for a song](docs/images/choices.png)
3. Open one and double-click a line. The song plays from there, and the highlight moves on with each line.

   ![The line being sung is highlighted](docs/images/lines.png)
4. If it's right, right-click any line and pick **Save these lyrics**.

Doubtful lyrics from the last folder search wait under **Need your choice**. Songs no service has are under **Not found**: double-click one to hear it. A list already on screen shows a change once you open it again.

The screenshots come from versions 1.4 and 1.6, so the home page now has one more row, **Song playing now**. Lyrics are blurred because they belong to their owners.

In Settings > Plugins you choose whether to accept word-by-word lyrics.

## Songs nobody has

Open a song in the panel, or search for its name, and click **Search Musixmatch**. It is also in the panel's menu and in each song's right-click menu. It opens Musixmatch's own search page in your browser, where you check whether the lyrics are right. The plugin never asks Musixmatch or copies anything from it: Musixmatch doesn't allow that without a license.

## Good to know

If another song cuts in while you listen line by line, the queue still holds lines added with Play Next or Add to Queue. Press **Play** at the top of the lyrics: it replaces the queue. Jumping by line needs an MP3; other formats play whole, with a mark on the seek bar for each line.

Apart from LRCLIB, these are private APIs with no public support. They can change or stop at any time, and their terms may not allow this use. The artist, title and length of the songs you look up are sent to the services you leave on. Lyrics belong to their owners.

## Develop

```sh
python -B -m unittest discover -s tests   # ffmpeg is needed for the folder tests
python -B tests/live.py                   # asks the real services
python tools/build.py                     # writes dist/multi-lyrics.roxp, which is kept in the repository
rox --check dist/multi-lyrics.roxp
```

MIT license.
