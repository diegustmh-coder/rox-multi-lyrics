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
4. Open [the Multi Lyrics window](#open-the-multi-lyrics-window) and turn on [lyrics in the Lyrics panel](#see-the-lyrics-while-a-song-plays).
5. Optional: turn off LRCLIB under Settings > Providers. rox asks it on its own too, and that copy can hold word timings.

The plugin runs **unconfined**, outside rox's sandbox, because the sandbox can't save `.lrc` files beside your music. It writes only `.lrc` files in the folder you name, and its reports and backups in rox's data folder.

rox switches the plugin off when you install a new version. Switch it on again in Settings > Plugins.

## Open the Multi Lyrics window

In rox's menu: **Window > New Window from Panel > Plugins > Multi Lyrics**.

Would you rather have it as a tab, beside Library and Playlists? In rox 2.5.2 on Windows, adding it from the Panels menu made rox close. An AI agent can add it while rox is closed: see [AGENTS.md](AGENTS.md#optional-put-the-panel-in-a-tab).

## See the lyrics while a song plays

1. In **Settings > Plugins**, switch on **Multi Lyrics** and its **Lyrics** switch.
2. In **Settings > Providers**, under **Lyrics**, turn on **Look Up When a Track Starts**. **Without it the panel always says "No lyrics"**, even when the song has its `.lrc`.
3. Open rox's **Lyrics** tab.
4. In Multi Lyrics, open **Already have lyrics**, then a song, and double-click the first row.

The first time takes about 2 seconds. The line being sung is highlighted, and clicking another one jumps to it.

![Lyrics in the Lyrics panel on the left, Multi Lyrics on the right](docs/images/panel-lyrics.png)

With that option on, rox also looks up and saves lyrics by itself for library songs that have none. If you listen line by line, the line is highlighted in Multi Lyrics' own list and the Lyrics panel stays empty.

## Use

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

If the song already has lyrics, **Your saved lyrics** come first and the others below, in case yours are wrong. Saving another one backs up the old file first.

Songs with lyrics are under **Already have lyrics**. Doubtful lyrics from the last folder search wait under **Need your choice**. Songs no service has are under **Not found**: double-click one to hear it. A list already on screen shows a change once you open it again.

Most screenshots come from versions 1.4 and 1.6. Since then the home page has a **Song playing now** row, and all saved lyrics are under **Already have lyrics**. Lyrics are blurred because they belong to their owners.

In Settings > Plugins you choose whether to accept word-by-word lyrics.



## Songs nobody has: Musixmatch

The plugin never asks Musixmatch: it only opens its search for you. To save lyrics you are looking at there, use a separate browser script, [`musixmatch-guardar-lrc.user.js`](extras/musixmatch-guardar-lrc.user.js). Its buttons are in Spanish.

### Install the script once

1. Install [Tampermonkey](https://www.tampermonkey.net/) in your browser.
2. In Chrome, right-click its icon, pick **Manage Extension** and turn on **Allow User Scripts**. The script doesn't show up without it.
3. Open [this link](https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/extras/musixmatch-guardar-lrc.user.js) and press **Install**. If you only see code, copy all of it, create a new script in Tampermonkey, paste it and save with Ctrl+S.

### Download lyrics

1. In Multi Lyrics, open **Not found**, right-click the song and pick **Search Musixmatch**. It searches for the song's title and artist. Press **Open Link** in the message. To change the search first, pick **Edit the search, then Musixmatch...**: choose another artist or title, or type your own.
2. On the site, open the right song. A box at the bottom right shows the number of lines and the length.
3. **Compare the length with your file's.** If they differ, it's another version and the lyrics will be out of time.
4. Press **Descargar .lrc** (Download). If the box says "Dale a reproducir", sign in and press play.
5. Put the file in the song's folder, with the same name as the song: `Artist - Title.mp3` and `Artist - Title.lrc`.
6. Open Multi Lyrics again: the song moves to **Already have lyrics** by itself.

The script reads only the song you have open, and doesn't download in bulk. It can stop working if Musixmatch changes its page. Lyrics are copyrighted: check Musixmatch's terms, keep them for yourself and don't publish them.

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
