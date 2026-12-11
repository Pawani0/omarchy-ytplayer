#!/usr/bin/env python3
"""Music backend for the YT Player Omarchy plugin: mpv plays audio via yt-dlp (no ads load) and a tiny
HTTP API on localhost serves state and takes commands. The plugin's QML is the only UI.
Run by the plugin on demand; keeps playing when the card is closed. `player.py --quit` stops it."""
import json, os, re, shutil, signal, socket, subprocess, sys, time, threading
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

NT = os.name == "nt"
HYPR = not NT and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))  # the Hyprland-only window code runs just there
FROZEN = getattr(sys, "frozen", False)  # running as the PyInstaller-built YT-Player.exe
HERE, PORT = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)), 8766  # where index.html and icon.svg live
if FROZEN: os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")  # bundled mpv, yt-dlp, deno
SOCK = r"\\.\pipe\ytplayer-mpv" if NT else "/tmp/ytplayer-mpv.sock"  # mpv's JSON IPC: a named pipe on Windows
DATA = Path(os.environ.get("APPDATA", Path.home())) / "ytplayer" if NT else Path.home() / ".config/ytplayer"
NOWIN = {"creationflags": 0x08000000} if NT else {}  # CREATE_NO_WINDOW: no console flashing for yt-dlp/mpv
SIZES = {"vinyl": (230, 310), "pill": (360, 76), "cassette": (320, 212), "island": (350, 150),
         "terminal": (330, 210), "glass": (290, 340), "orbit": (290, 310), "edge": (300, 84)}
SKINS = ("vinyl", "pill", "cassette", "island", "terminal", "glass", "orbit", "edge")  # styles shared by the card and the app window
WIN = 'window = "title:^(YT Player)$"'  # Hyprland 0.57+ takes Lua dispatchers
CFG_FILE = DATA / "config.json"
cfg = {"source": "",       # last thing you loaded (link or search)
       "browser": "",      # optional: browser whose login cookies yt-dlp reuses (needs secretstorage)
       "cookies": "",      # or a cookies.txt path (wins over browser)
       "shuffle": False, "skin": "vinyl", "mpv_args": []}
if CFG_FILE.exists():
    cfg.update(json.loads(CFG_FILE.read_text()))

def log(*a):
    """Append to player.log next to the config: the Windows exe has no console, so this is how problems get reported."""
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        with open(DATA / "player.log", "a", encoding="utf-8") as f: f.write(time.strftime("%H:%M:%S ") + " ".join(map(str, a)) + "\n")
    except OSError: pass

def save_cfg():
    CFG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CFG_FILE.write_text(json.dumps(cfg, indent=2))

class Pipe:
    """Just enough of a text file over mpv's Windows named pipe: write, flush, readline, close."""
    def __init__(self): self.f = open(SOCK, "r+b", 0)
    def write(self, t): self.f.write(t.encode())
    def flush(self): pass
    def readline(self):
        b = b""
        while not b.endswith(b"\n"):
            c = self.f.read(1)
            if not c: break
            b += c
        return b.decode()
    def close(self): self.f.close()

def mpv(*cmds):
    out = [None] * len(cmds)
    try:
        if NT: f = s = Pipe()
        else:
            s = socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect(SOCK)
            f = s.makefile("rw")
        for i, c in enumerate(cmds):
            f.write(json.dumps({"command": c, "request_id": i + 1}) + "\n")
        f.flush()
        n = 0
        while n < len(cmds):
            line = f.readline()
            if not line: break
            m = json.loads(line)
            if "request_id" in m:
                out[m["request_id"] - 1] = m.get("data"); n += 1
        s.close()
    except (OSError, ValueError):
        pass
    return out

# The queue: yt-dlp needs ~7s per track, so resolve the next few in parallel while one plays
# and hand mpv direct stream URLs. items[i] lines up with mpv's playlist entry i.
q = {"items": [], "appended": 0, "gen": 0, "start": 0, "busy": False, "open_search": False}
lock, pool, futs = threading.Lock(), ThreadPoolExecutor(3), {}
AHEAD = 4  # tracks kept resolved beyond the current one

def ytdl_args():
    return ["--cookies", cfg["cookies"]] if cfg["cookies"] else ["--cookies-from-browser", cfg["browser"]] if cfg["browser"] else []

def entries(src):
    """(id, title, artist) for up to 25 tracks of a link, without resolving streams."""
    r = subprocess.run(["yt-dlp", "--flat-playlist", "--yes-playlist", "-I1:25", *ytdl_args(), "--print", "%(id)s\t%(title)s\t%(uploader,channel)s", src],
                       capture_output=True, text=True, timeout=60, **NOWIN)
    out = []
    for line in r.stdout.splitlines():
        p = (line.split("\t") + ["", ""])[:3]
        if re.fullmatch(r"[\w-]{11}", p[0]): out.append({"id": p[0], "title": p[1], "artist": "" if p[2] == "NA" else p[2]})
    return out

def playable(url):
    """YouTube often hands out stream URLs that answer 403; mpv would fail on them and skip the track. Ask for 1 byte first."""
    import urllib.request
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-0", "User-Agent": "libmpv"}), timeout=8) as r:
            return r.status in (200, 206)
    except Exception:
        return False

def _try(vid, fmt):
    """(url or None, whether yt-dlp itself produced a URL). The URL is only returned if mpv will be able to open it."""
    r = subprocess.run(["yt-dlp", "-f", fmt, "-g", "--no-playlist", *ytdl_args(), f"https://www.youtube.com/watch?v={vid}"],
                       capture_output=True, text=True, timeout=90, **NOWIN)
    url = r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None
    return (url if url and playable(url) else None), bool(url)

def resolve(vid):
    """A stream URL mpv can open, or None. YouTube answers 403 for a changing share of URLs, so: best audio first, and if
    that one is refused, race a few other formats at once (128k audio, 360p with audio, 48k audio) and take the first that works."""
    url, got = _try(vid, "bestaudio")
    if url or not got: return url  # worked, or yt-dlp itself failed (private, region-locked...)
    for _ in range(3):
        ex = ThreadPoolExecutor(3)
        try:
            for f in as_completed([ex.submit(_try, vid, fmt) for fmt in ("140", "18", "139")]):
                if f.result()[0]: return f.result()[0]
        finally: ex.shutdown(wait=False)
    return None

def resolver():
    """Keeps tracks [current .. current+AHEAD] resolved and appended to mpv, in order."""
    while True:
        time.sleep(.3)
        try:
            with lock:
                items, app, gen = q["items"], q["appended"], q["gen"]
                cur = mpv(["get_property", "playlist-pos"])[0]
                for it in items[app:max(app, min(len(items), (cur if isinstance(cur, int) and cur >= 0 else 0) + AHEAD + 1))]:
                    if (gen, it["id"]) not in futs: futs[(gen, it["id"])] = pool.submit(resolve, it["id"])
                if app >= len(items): continue
                f = futs.get((gen, items[app]["id"]))
                if not f or not f.done(): continue
                url, it = f.result(), items[app]
                if not url:
                    log("dropped (no playable URL):", it["id"], it["title"][:50])
                    del items[app]  # unplayable (private, region-locked...): skip so indexes stay aligned
                    continue
                opts = {"force-media-title": it["title"]}
                if app == 0 and q["start"]: opts["start"] = str(q["start"])
                mpv(["loadfile", url, "append-play", -1, opts])
                q["appended"] += 1
            futs.pop((gen, it["id"]), None)
        except Exception:
            pass

def play(items, start=0):
    with lock:
        q.update(items=items, appended=0, gen=q["gen"] + 1, start=start, busy=False)
        mpv(["playlist-clear"], ["stop"])

def state(web=False):
    gp = lambda p: ["get_property", p]
    pause, i, pos, dur = mpv(gp("pause"), gp("playlist-pos"), gp("time-pos"), gp("duration"))
    it = q["items"][i] if isinstance(i, int) and 0 <= i < min(q["appended"], len(q["items"])) else None
    idle = "Loading…" if cfg["source"] else "Search a song or paste a link"
    search = False
    if web: search, q["open_search"] = q["open_search"], False  # only the app page consumes the "open search" nudge
    if q["busy"]: it, idle = None, "Loading…"
    return {"pause": bool(pause), "title": it["title"] if it else idle, "artist": it["artist"] if it else "", "pos": pos or 0,
            "dur": dur or 0, "id": it["id"] if it else "", "skin": cfg["skin"], "search": search}

radio_url = lambda v: f"https://www.youtube.com/watch?v={v}&list=RD{v}"  # YouTube's autoplay mix

def load(src, start=0, vid=""):
    q["busy"] = True  # the widget shows Loading… while the search runs
    try: _load(src, start, vid)
    finally: q["busy"] = False

def _load(src, start=0, vid=""):
    """src: a link or a search. vid: resume this track (by id) instead of starting at the top."""
    src = src.strip()
    if not src: return
    head = None  # the first track, known before the mix list is, so it can start resolving at once
    if re.match(r"https?://", src):
        m = re.search(r"[?&]v=([\w-]{11})|youtu\.be/([\w-]{11})", src)
        if m and "list=" not in src: src = radio_url(m.group(1) or m.group(2))
    else:  # search: one yt-dlp call finds the top hit and its stream, so it can play straight away
        r = subprocess.run(["yt-dlp", "-f", "bestaudio", *ytdl_args(), "--print", "%(id)s\t%(title)s\t%(uploader,channel)s\t%(url)s", f"ytsearch1:{src}"],
                           capture_output=True, text=True, timeout=90, **NOWIN)
        p = (r.stdout.strip().splitlines() or [""])[0].split("\t") + ["", "", ""]
        if not re.fullmatch(r"[\w-]{11}", p[0]): return
        head, src = {"id": p[0], "title": p[1], "artist": "" if p[2] == "NA" else p[2]}, radio_url(p[0])
        if p[3].startswith("http") and playable(p[3]):
            f = Future(); f.set_result(p[3]); futs[(q["gen"] + 1, p[0])] = f  # already resolved: no second 7s wait
    cfg["source"] = src; save_cfg()
    if vid and "list=RD" in src: src = radio_url(vid)  # mixes change over time: rebuild one around the saved track
    mix = re.search(r"list=RD([\w-]{11})", src)
    head = head or ({"id": vid or mix[1], "title": "Loading…", "artist": ""} if (vid or mix) else None)
    if head:
        play([head], start if vid else 0); g = q["gen"]  # starts now; the rest of the mix joins behind it
        items = entries(src)
        with lock:
            if q["gen"] == g and q["items"] and q["items"][0]["id"] == head["id"]:
                k = next((n for n, e in enumerate(items) if e["id"] == head["id"]), -1)
                q["items"][0] = items[k] if k >= 0 else head
                q["items"][1:] = items[k + 1:] + items[:max(k, 0)] if k >= 0 else items
    else:
        items = entries(src)
        play(items, 0)

def next_track():
    for _ in range(150):  # wait (up to 15s) for the next track to finish resolving
        i = mpv(["get_property", "playlist-pos"])[0]
        if not isinstance(i, int) or q["appended"] > i + 1 or q["appended"] >= len(q["items"]): break
        time.sleep(.1)
    mpv(["playlist-next"])

CMDS = {"toggle": ["cycle", "pause"], "prev": ["playlist-prev"]}

def hypr(*a):
    if not HYPR: return ""
    return subprocess.run(["hyprctl", *a], capture_output=True, text=True).stdout

def dsp(call, **kw):
    args = ", ".join([*(f"{k} = {v}" for k, v in kw.items()), WIN])
    hypr("dispatch", f"hl.dsp.window.{call}({{ {args} }})")

def resize(skin):
    w, h = SIZES[skin]
    dsp("resize", x=w, y=h, exact="true")
    c = client()
    if c:  # a bigger style must not spill off the screen
        x, y = clamp(c["at"][0], c["at"][1], w, h)
        dsp("move", x=x, y=y, exact="true")

def mon():
    ms = json.loads(hypr("monitors", "-j") or "[]")
    m = next((m for m in ms if m.get("focused")), None) or (ms[0] if ms else {"x": 0, "y": 0, "width": 1920, "height": 1080, "scale": 1})
    return m["x"], m["y"], int(m["width"] / m["scale"]), int(m["height"] / m["scale"])

def clamp(x, y, w, h):
    """Keep the widget fully on screen (below the 30px bar)."""
    mx, my, mw, mh = mon()
    return max(mx, min(x, mx + mw - w)), max(my + 30, min(y, my + mh - h))

def place():
    for _ in range(75):  # wait up to 15s for the window
        if client(): break
        time.sleep(.2)
    else: return
    w, h = SIZES[cfg["skin"]]
    mx, my, mw, mh = mon()
    x, y = clamp(cfg.get("x", mx + mw - w - 24), cfg.get("y", my + mh - h - 24), w, h)
    dsp("float", action='"enable"'); resize(cfg["skin"])
    dsp("move", x=x, y=y, exact="true")
    dsp("pin"); dsp("set_prop", prop='"border_size"', value=0)

def client():
    """The widget's Hyprland window, or None."""
    return next((c for c in json.loads(hypr("clients", "-j") or "[]") if c["title"] == "YT Player"), None)

ui = None  # the chromium window; closing it never stops the music

def no_titlebar():
    """Make chromium use the compositor's decorations (Hyprland draws none) instead of its own title bar."""
    p = Path.home() / ".cache/ytplayer-chromium/Local State"  # custom_chrome_frame is a Local State pref
    p.parent.mkdir(parents=True, exist_ok=True)
    d = json.loads(p.read_text()) if p.exists() else {}
    d.setdefault("browser", {})["custom_chrome_frame"] = False
    p.write_text(json.dumps(d))

def browser():
    """An Edge/Chrome/Chromium to show the page in app mode (a window without tabs), or None."""
    for n in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        if p := shutil.which(n): return p
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            p = Path(os.environ.get(env, "")) / rel
            if p.is_file(): return str(p)

def window_cmd():
    """Command for the app window on Windows/macOS/other Linux: pywebview (frameless, draggable) if installed."""
    url, (w, h) = f"http://127.0.0.1:{PORT}", SIZES[cfg["skin"]]
    import importlib.util
    xy = [str(cfg.get("x", "")), str(cfg.get("y", ""))]
    if FROZEN: return [sys.executable, "--webview", url, str(w), str(h), *xy]  # the exe is its own window process
    if importlib.util.find_spec("webview"):
        return [sys.executable, str(Path(__file__).resolve().with_name("window.py")), url, str(w), str(h), *xy]
    b = browser()
    if b: return [b, f"--app={url}", f"--window-size={w},{h}", f"--user-data-dir={DATA / 'browser'}", "--no-first-run", "--disable-dev-tools"]

def show():
    global ui
    if ui and ui.poll() is None: return
    if not HYPR:
        cmd = window_cmd()
        if cmd: ui = subprocess.Popen(cmd, **NOWIN)
        elif sys.stdout: print("No pywebview, Edge or Chrome found: open http://127.0.0.1:%d in a browser" % PORT)
        return
    no_titlebar()
    ui = subprocess.Popen(["chromium", f"--app=http://127.0.0.1:{PORT}", "--ozone-platform=x11",
                           "--disable-dev-tools", f"--user-data-dir={Path.home()}/.cache/ytplayer-chromium", "--no-first-run"])
    threading.Thread(target=place, daemon=True).start()

def hide():
    if ui and ui.poll() is None: ui.terminate()

def toggle_window():
    hide() if ui and ui.poll() is None else show()

def search_window():
    """search: bring the window up (even if hidden), focus it and open the search box."""
    was_up = bool(ui and ui.poll() is None)
    show(); q["open_search"] = True
    if not HYPR: return  # no compositor to ask for focus; the page opens its search box by itself
    for _ in range(50):  # focus once the window exists
        if client(): break
        time.sleep(.2)
    for _ in range(1 if was_up else 3):  # a fresh window needs a moment before it keeps focus
        time.sleep(0 if was_up else 1)
        dsp_focus()

def dsp_focus():
    hypr("dispatch", f"hl.dsp.focus({{ {WIN} }})")

def hsock(cmd):
    """One-shot Hyprland IPC (no process spawn: dragging needs ~60 calls/s)."""
    s = socket.socket(socket.AF_UNIX); s.settimeout(1)
    s.connect(f'{os.environ["XDG_RUNTIME_DIR"]}/hypr/{os.environ["HYPRLAND_INSTANCE_SIGNATURE"]}/.socket.sock')
    s.sendall(cmd.encode()); out = b""
    while (b := s.recv(65536)): out += b
    s.close(); return out.decode()

drag = {"on": False}

def drag_loop():
    t = time.time()
    while drag["on"] and time.time() - t < 60:  # 60s cap if the mouse-up never arrives
        try:
            c = json.loads(hsock("j/cursorpos"))
            drag["x"], drag["y"] = clamp(drag["wx"] + c["x"] - drag["cx"], drag["wy"] + c["y"] - drag["cy"], *SIZES[cfg["skin"]])
            hsock(f'dispatch hl.dsp.window.move({{ x = {drag["x"]}, y = {drag["y"]}, exact = true, {WIN} }})')
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(.012)

def drag_start():
    if not HYPR: return  # pywebview's easy_drag moves the window elsewhere
    c, w = json.loads(hsock("j/cursorpos")), client()
    if not w or drag["on"]: return
    drag.update(on=True, cx=c["x"], cy=c["y"], wx=w["at"][0], wy=w["at"][1], x=w["at"][0], y=w["at"][1])
    threading.Thread(target=drag_loop, daemon=True).start()

def drag_stop():
    if drag["on"] and HYPR:
        drag["on"] = False; cfg["x"], cfg["y"] = drag["x"], drag["y"]; save_cfg()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/state": return self.send(state(web="web" in parse_qs(u.query)))
        self.send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")  # the app window
    def do_POST(self):
        u = urlparse(self.path); q_ = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/cmd":
            c = q_.get("c")
            if c == "seek": mpv(["seek", float(q_.get("v", 0)), "absolute-percent"])
            elif c == "next": next_track()
            elif c in CMDS: mpv(CMDS[c])
        elif u.path == "/api/load": threading.Thread(target=load, args=(q_.get("q", ""),), daemon=True).start()
        elif u.path == "/api/radio":
            if state()["id"]: threading.Thread(target=load, args=(radio_url(state()["id"]),), daemon=True).start()
        elif u.path == "/api/window":  # app window: show / hide / toggle / search
            a = q_.get("a")
            if a == "toggle": toggle_window()
            elif a == "show": show()
            elif a == "hide": hide()
            elif a == "search": threading.Thread(target=search_window, daemon=True).start()
        elif u.path == "/api/pos": cfg["x"], cfg["y"] = int(q_.get("x", 0)), int(q_.get("y", 0)); save_cfg()  # pywebview reports moves
        elif u.path == "/api/drag": drag_start() if q_.get("s") == "start" else drag_stop()
        elif u.path == "/api/hide": hide()
        elif u.path == "/api/quit": stop.set()
        elif u.path == "/api/skin":
            if q_.get("name") in SKINS:  # one style for the card and the app window
                cfg["skin"] = q_["name"]; save_cfg(); resize(cfg["skin"])
        self.send({})

ICON = HERE / "icon.svg"

def install_launcher():
    """App-menu entry for the app window. Idempotent; run by the plugin when it loads."""
    if NT: return install_windows_shortcut()
    apps = Path.home() / ".local/share/applications"; apps.mkdir(parents=True, exist_ok=True)
    icons = Path.home() / ".local/share/icons/hicolor/scalable/apps"; icons.mkdir(parents=True, exist_ok=True)
    (icons / "ytplayer.svg").write_text(ICON.read_text())
    entry = ("[Desktop Entry]\nType=Application\nName=YT Player\nComment=Ad-free YouTube music player\n"
             f"Exec={sys.executable} {Path(__file__).resolve()} --window\nIcon=ytplayer\nTerminal=false\nCategories=AudioVideo;Audio;Player;\n")
    f = apps / "ytplayer.desktop"
    if not f.exists() or f.read_text() != entry: f.write_text(entry)

def install_windows_shortcut():
    """Start-menu shortcut "YT Player" that runs this script with --window (no console)."""
    lnk = Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs\YT Player.lnk"
    if FROZEN: target, args = sys.executable, ""
    else: target, args = Path(sys.executable).with_name("pythonw.exe"), f'"{Path(__file__).resolve()}" --window'
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');$s.TargetPath='{target}';"
          f"$s.Arguments='{args}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, **NOWIN)

def alive():
    """Is a player already serving on our port?"""
    import urllib.request
    try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/state", timeout=1).read(); return True
    except OSError: return False

stop = threading.Event()  # set by /api/quit or a signal: leave the main loop and clean up

def post(path):
    import urllib.request
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method="POST"), timeout=5).read()

def main():
    if "--install" in sys.argv:
        install_launcher(); return
    if "--quit" in sys.argv:
        if alive(): post("/api/quit")
        return
    if "--webview" in sys.argv:  # the exe re-runs itself as the window process
        import window; window.run(sys.argv[sys.argv.index("--webview") + 1:]); return
    if FROZEN and not {"--show", "--install", "--quit"} & set(sys.argv): sys.argv.append("--window")  # double-click = open
    if "--window" in sys.argv:  # what the app-menu entry runs: start if needed, otherwise show/hide the window
        if alive(): post("/api/window?a=toggle")
        else:
            py = Path(sys.executable)
            if NT and not FROZEN and py.with_name("pythonw.exe").exists(): py = py.with_name("pythonw.exe")  # no console window
            me = [str(py)] if FROZEN else [str(py), str(Path(__file__).resolve())]
            kw = {"creationflags": 0x00000008 | 0x00000200 | 0x08000000} if NT else {"start_new_session": True}  # detached
            subprocess.Popen([*me, "--show"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return
    log("start", "frozen" if FROZEN else "script", sys.argv[1:])
    try: srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)  # binding first doubles as the "already running" check
    except OSError: log("port busy"); sys.exit("already running")
    log("bound", PORT)
    cmd = ["mpv", "--no-video", "--idle=yes", "--no-terminal", "--loop-playlist=inf",
           "--demuxer-readahead-secs=60", "--cache-secs=120", f"--input-ipc-server={SOCK}", *cfg["mpv_args"]]
    if cfg["shuffle"]: cmd.append("--shuffle")
    for sg in (signal.SIGTERM, signal.SIGINT): signal.signal(sg, lambda *_: stop.set())  # quit: run the cleanup below
    log("mpv:", shutil.which("mpv"))
    player = subprocess.Popen(cmd, **NOWIN)
    log("mpv started", player.pid)
    if FROZEN:  # YouTube breaks old yt-dlp often: keep the bundled one current (the install folder is user-writable)
        threading.Thread(target=lambda: subprocess.run(["yt-dlp", "-U"], capture_output=True, timeout=180, **NOWIN), daemon=True).start()
    threading.Thread(target=resolver, daemon=True).start()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log("serving")
    if cfg["source"]:  # pick up where you left off
        r = cfg.get("resume") or {}
        threading.Thread(target=load, args=(cfg["source"], r.get("t", 0), r.get("id", "")), daemon=True).start()
    try:
        if "--show" in sys.argv: show(); log("window cmd:", window_cmd() if not HYPR else "hyprland")
        while not stop.is_set(): stop.wait(1)  # a timeout, so Windows still sees Ctrl+C
    finally:
        st = state()
        if st["id"]: cfg["resume"] = {"id": st["id"], "t": int(st["pos"])}; save_cfg()
        player.terminate()
        if ui and ui.poll() is None: ui.terminate()

if __name__ == "__main__":
    try: main()
    except SystemExit: raise
    except BaseException:
        import traceback; log(traceback.format_exc()); raise
import utils.transport
import utils.session
