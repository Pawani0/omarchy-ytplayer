#!/usr/bin/env python3
"""The app window for Windows/macOS/Linux without Hyprland: the player page in a frameless, always-on-top,
draggable pywebview window. Run by player.py: window.py URL WIDTH HEIGHT [X Y]. Needs `pip install pywebview`."""
import sys, urllib.request
import webview

url, w, h = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
pos = [int(a) for a in sys.argv[4:6] if a.lstrip("-").isdigit()]
if len(pos) < 2:  # first run: bottom-right of the main screen
    s = webview.screens[0] if webview.screens else None
    pos = [(s.width - w - 24) if s else None, (s.height - h - 72) if s else None]

class Api:  # called by the page when you change style
    def resize(self, w, h): win.resize(int(w), int(h))

win = webview.create_window("YT Player", url, width=w, height=h, x=pos[0], y=pos[1], frameless=True, easy_drag=True,
                            on_top=True, resizable=False, js_api=Api())

def moved(x, y):  # remember where you put it
    try: urllib.request.urlopen(urllib.request.Request(f"{url}/api/pos?x={int(x)}&y={int(y)}", method="POST"), timeout=2).read()
    except OSError: pass

win.events.moved += moved
webview.start()
