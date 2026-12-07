# YT Player for Omarchy

An ad-free YouTube music player with two faces that share one player, so they always agree:

- **A bar widget.** Click the music note on the bar and a themed card drops down: search a song or paste a playlist
  link, skip, seek, play "related songs" (YouTube's autoplay mix), pick a style.
- **An app window ("YT Player" in your app menu).** A small floating, pinned widget (bottom-right) that resizes to fit the chosen style; drag any empty part to move it; the spot is remembered.
  Eight shared styles (vinyl, pill, cassette, island, terminal, glass, orbit, edge): changing the style in the
  card or the app changes it in both.

Pause in one and the other pauses; change the song in one and the other follows. Hide the app window or
close the card and the music keeps playing. Quit (power button) stops everything.

## Install
Needs Hyprland 0.57+ (Omarchy), `mpv`, `yt-dlp`, `chromium`, `python3` and `node` (yt-dlp uses it to unlock streams).

    omarchy plugin add https://github.com/Pawani0/omarchy-ytplayer.git --enable

That adds the bar widget. The first time the plugin loads it also writes an app-menu entry and icon
(`~/.local/share/applications/ytplayer.desktop`), so "YT Player" shows up in your launcher. Pin it to the dock with
`omarchy dock pin ytplayer`.

## Use
- **Bar icon:** left click opens/closes the card, middle click plays/pauses, right click skips.
- **Card:** type and press Enter to search or load a link. Buttons: previous, play/pause, next, open the app
  window, related songs, change style, quit.
- **App window:** open it from the app menu (click again to hide it; the music keeps playing). Keys: `/` search, `r` related songs, `s` or `1`-`8` change style, space play/pause, `n`/`b` next/back.
  Hover for its buttons.
- **Shortcut (optional)**, in `~/.config/hypr/bindings.lua`:
  `o.bind("SUPER + ALT + M", "Music search", "omarchy-shell rishabhpawani.ytplayer search")`
  (also: `toggle`, `playPause`, `next`, `previous`).

## How it works
`backend/player.py` is one small local process (127.0.0.1:8766) started on first use. It drives mpv, resolves tracks
with yt-dlp a few ahead of time so skipping is instant, serves the app window (`backend/index.html`), and manages
its window. `YtPlayer.qml` is the bar card. Both talk to that process, which is why they stay in sync. It remembers
your last song, styles and the widget's position (`~/.config/ytplayer/config.json`) and resumes next time.
Cover art loads from `i.ytimg.com`; nothing else touches the network except yt-dlp talking to YouTube.

## Windows (experimental, untested by the author)
The backend and the app window are cross-platform; the bar widget is Omarchy-only.
1. Install the tools: `winget install mpv yt-dlp` (and Python 3 from python.org if you don't have it).
2. Optional but recommended, for a frameless draggable widget: `pip install pywebview`.
   Without it the widget opens in an Edge/Chrome app window instead (it has a title bar).
3. Run `pythonw backend\player.py --install` once: it adds a "YT Player" Start-menu shortcut.
   Or just run `pythonw backend\player.py --window` (run it again to hide/show the window).

Config lives in `%APPDATA%\ytplayer`. Please open an issue with details if something is off. macOS is next.

## Good to know
- Public videos and playlists only. Private ones need cookies: set `"cookies"` (a cookies.txt path) in the config.
- **Disclaimer:** this plays YouTube audio through yt-dlp and mpv instead of YouTube's own player, which is
  against YouTube's terms of service. You are responsible for how you use it; check the terms and decide for
  yourself. It is not affiliated with or endorsed by YouTube or Google, and it can break whenever YouTube changes.
  Keep yt-dlp updated.
