# YT Player for Omarchy

A small music player for your desktop that plays YouTube audio through [mpv](https://mpv.io) and
[yt-dlp](https://github.com/yt-dlp/yt-dlp): no browser tab, no login, no video. It lives in two places at once,
the Omarchy bar and a little floating widget, and the two always stay in sync.

![The eight styles of the widget](docs/styles.png)

## What you get

- **A bar widget.** Click the music note in the bar and a themed card drops down. Search a song, paste a link or a
  playlist, seek, skip, play "related songs", change the style.
- **A floating app widget.** "YT Player" appears in your app menu. It is a small always-on-top window you can drag
  anywhere, in eight styles: vinyl, pill, cassette, island, terminal, glass, orbit and edge.
- **One player behind both.** Pause in one and the other pauses; change the song or the style in one and the other
  follows. Hide the widget or close the card and the music keeps playing.
- **Fast skipping.** The next few tracks are resolved in the background, so "next" doesn't wait on yt-dlp.
- **Picks up where you left off.** It remembers your last song, position, style and where you put the widget.

## Install (Omarchy)

1. Install the dependencies:

       sudo pacman -S mpv yt-dlp chromium python nodejs

   (`nodejs` is used by yt-dlp to unlock some streams. Omarchy already ships most of these.)

2. Add the plugin:

       omarchy plugin add https://github.com/Pawani0/omarchy-ytplayer.git --enable

3. Click the music note in the bar, type a song name and press Enter.

The first time the plugin loads it also adds "YT Player" to your app menu. To pin that to the dock:
`omarchy dock pin ytplayer`. To update later: `omarchy plugin update rishabhpawani.ytplayer`, then restart the shell
with `omarchy-restart-shell` (reloading plugins alone can leave the old UI running).

Requires Hyprland 0.57+ as shipped with a current Omarchy.

## Using it

| Where | What |
|---|---|
| Bar icon | left click opens/closes the card, middle click play/pause, right click next |
| Card | type + Enter to search or load a link; buttons for previous, play/pause, next, app window, related songs, style, quit |
| App widget | click empty space and drag to move it; hover for the buttons; open it again from the menu to hide it |
| App widget keys | `/` search, `r` related songs, `s` or `1`-`8` change style, space play/pause, `n` next, `b` back |

What you can load: a song name (plays the top result, then continues with YouTube's autoplay mix), a video link,
or a playlist link. The power button quits everything, including mpv.

**Optional keyboard shortcut**, in `~/.config/hypr/bindings.lua`:

    o.bind("SUPER + ALT + M", "Music search", "omarchy-shell rishabhpawani.ytplayer search")

Other commands you can bind: `toggle`, `playPause`, `next`, `previous`.

## Windows (experimental)

Download **`YT-Player-Setup.exe`** from the [Releases page](https://github.com/Pawani0/omarchy-ytplayer/releases),
run it, then open "YT Player" from the Start menu. Nothing else to install: mpv, yt-dlp and everything they need
are included, and yt-dlp updates itself on launch. There is also a `YT-Player-portable.zip` if you'd rather just
unzip and double-click `YT-Player.exe`.

- Windows will probably show "Windows protected your PC" because the app isn't code-signed. Click **More info**,
  then **Run anyway**. If you'd rather not, you can read and build it yourself: the source is here.
- The window uses the Edge WebView2 runtime that ships with Windows 10 and 11.
- Settings and a log (`player.log`) live in `%APPDATA%\ytplayer`. If something is off, attach that log to an issue.
- It is a first version and I could only test parts of it without a real Windows machine (startup, the player's
  connection to mpv, and the window process under Wine). Playing a song end to end on Windows is not verified yet,
  so please report what you see.

The Omarchy bar widget is Linux-only. Running from source instead (needs Python 3, mpv, yt-dlp):
`pip install pywebview`, then `pythonw backend\player.py --window`. macOS is planned.

## Settings

Settings live in `~/.config/ytplayer/config.json` (`%APPDATA%\ytplayer` on Windows). Stop the player before editing.

| Key | Meaning |
|---|---|
| `skin` | the style: `vinyl`, `pill`, `cassette`, `island`, `terminal`, `glass`, `orbit`, `edge` |
| `cookies` | path to a `cookies.txt`, only needed for private playlists |
| `browser` | or a browser name whose cookies yt-dlp should reuse |
| `shuffle` | `true` to shuffle |
| `mpv_args` | extra mpv arguments, e.g. `["--volume=60"]` |

## Troubleshooting

- **Nothing plays / "Loading…" forever:** update yt-dlp (`sudo pacman -Syu yt-dlp`). YouTube changes often and old
  versions stop working. Make sure `mpv`, `yt-dlp` and `node` are on your `PATH`.
- **The card looks outdated after an update:** run `omarchy-restart-shell`.
- **A private playlist fails:** only public videos and playlists work unless you set `cookies`.
- **Everything is stuck:** `python3 ~/.config/omarchy/plugins/rishabhpawani.ytplayer/backend/player.py --quit`, then
  start it again from the bar or the menu.

## How it works

`backend/player.py` is one small local process on `127.0.0.1:8766`, started on first use. It drives mpv through its
JSON IPC, resolves tracks with yt-dlp a few ahead of time, and serves the widget page (`backend/index.html`) plus a
tiny HTTP API. `YtPlayer.qml` (the bar card) and the widget are both clients of that API, which is why they stay in
sync. Nothing leaves your machine except yt-dlp talking to YouTube and cover art loading from `i.ytimg.com`.

    YtPlayer.qml ──┐
                   ├── HTTP ── player.py ── mpv (JSON IPC) ── audio
    backend/       │              └── yt-dlp ── YouTube
    index.html ────┘

## Disclaimer

This plays YouTube audio through yt-dlp and mpv instead of YouTube's own player, which is against YouTube's terms of
service. You are responsible for how you use it, so check the terms and decide for yourself. It is not affiliated
with or endorsed by YouTube or Google, and it can break whenever YouTube changes something.

## Contributing

Issues and pull requests are welcome, especially Windows and macOS fixes. It is a hobby project, so replies may
not be instant.
