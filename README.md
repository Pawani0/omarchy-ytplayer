# YT Player for the Omarchy bar

An ad-free YouTube music player card for the Omarchy shell. Click the music-note on the bar and a themed card
drops down: search a song or paste a playlist link, skip, seek, play "related songs" (YouTube's autoplay mix),
and pick one of three styles (vinyl, cover, terminal). Close the card and the music keeps playing.

## Install
Needs `mpv`, `yt-dlp`, `python3` and `node` (yt-dlp uses it to unlock streams).

    omarchy plugin add <this-repo-git-url> --enable
    # or copy this folder to ~/.config/omarchy/plugins/rishabhpawani.ytplayer and run:
    omarchy bar put rishabhpawani.ytplayer

## Use
- Left click the bar icon: open or close the card. Middle click: play/pause. Right click: next track.
- In the card: type in the box and press Enter to search or load a link. Buttons: previous, play/pause, next,
  related songs, change style, quit (stops the music).
- Optional shortcut, in `~/.config/hypr/bindings.lua`:
  `o.bind("SUPER + ALT + M", "Music search", "omarchy-shell rishabhpawani.ytplayer search")`
  (also: `toggle`, `playPause`, `next`, `previous`).

## How it works
`YtPlayer.qml` is only the UI. On first use it starts `backend/player.py`, a small local process (127.0.0.1:8766)
that drives mpv and resolves tracks with yt-dlp, a few ahead of time so skipping is instant. It remembers your
last song and style (`~/.config/ytplayer/config.json`) and resumes there next time. Cover art loads from
`i.ytimg.com`; nothing else touches the network except yt-dlp talking to YouTube.

## Good to know
- Public videos and playlists only. Private ones need cookies: set `"cookies"` (a cookies.txt path) in the config.
- It plays YouTube without the official player, which is against YouTube's terms of service, and it can break when
  YouTube changes. Keep yt-dlp updated. Personal use only.
