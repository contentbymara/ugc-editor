import sys, os, re, json, subprocess
import numpy as np
from faster_whisper import WhisperModel

J = sys.argv[1]; names = sys.argv[2:]
fin = os.path.join(J, "Finished videos"); work = os.path.join(J, ".work", "cap"); os.makedirs(work, exist_ok=True)
m = WhisperModel("medium", compute_type="int8")

FIX = {"1995": "$19.95", "$10.95": "$19.95", "$17.95": "$19.95", "3.95": "$19.95", "hyposnax": "hypo snacks",
       "hyposnacks": "hypo snacks", "mr.": "Mr", "mr": "Mr", "links": "link's", "tree": "two", "foods": "food's",
       "cafe": "café", "cafes": "cafés", "outcomes": "out comes", "i": "I"}
TITLE = ["what's", "the", "time", "mr", "wolf"]

def words_of(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    segs, _ = m.transcribe(a, language="en", word_timestamps=True, initial_prompt="What's the Time Mr Wolf. Hypo snacks. $19.95. Link's in the bio. Café.")
    out = []
    for s in segs:
        for w in s.words:
            t = w.word.strip()
            if t: out.append([t, w.start, w.end])
    return out

def clean(ws):
    for w in ws:
        core = re.sub(r"[.,?!]+$", "", w[0]); tail = w[0][len(core):]
        k = core.lower().lstrip("-")
        if k in FIX:
            rep = FIX[k]
            if core[:1].isupper() and rep[:1].isalpha(): rep = rep[0].upper() + rep[1:]
            w[0] = rep + tail
        w[0] = w[0].replace("-year", "-year").replace("Mr.", "Mr")
    # fix "five -year -old" tokens
    merged = []
    for w in ws:
        if merged and w[0].startswith("-"):
            merged[-1][0] += w[0]; merged[-1][2] = w[2]
        else:
            merged.append(w)
    ws = merged
    # title case the game name
    low = [re.sub(r"[^a-z']", "", w[0].lower()) for w in ws]
    for i in range(len(ws) - 4):
        if low[i:i + 5] == TITLE:
            for j, cap in zip(range(i, i + 5), ["What's", "the", "Time", "Mr", "Wolf"]):
                tail = re.sub(r"^[A-Za-z']+", "", ws[j][0]); ws[j][0] = cap + tail
    # "two pack" -> "two-pack"
    for i in range(len(ws) - 1):
        if ws[i][0].lower() == "two" and ws[i + 1][0].lower().startswith("pack"):
            ws[i][0] = "two-" + ws[i + 1][0]; ws[i][2] = ws[i + 1][2]; ws[i + 1][0] = ""
    ws = [w for w in ws if w[0]]
    # join "$19" + ".95"
    j = []
    for w in ws:
        if j and re.match(r"^\.\d", w[0]) and re.search(r"\d$", j[-1][0]):
            j[-1][0] += w[0]; j[-1][2] = w[2]
        else:
            j.append(w)
    ws = j
    for w in ws:
        if re.match(r"^\$?19\.?95", w[0].replace(" ", "")): w[0] = "$19.95" + re.sub(r"^[\$\d\s]*\.?\d*\.?\d*", "", w[0].replace("$19.95","").replace("19.95","").replace("1995",""))
    # phrase fixes: (lowercase words) -> replacement words
    PH = [(["all", "my", "kids"], ["While", "my", "kids"]), (["five", "year", "old"], ["Five-year-old,"]),
          (["five-year-old"], ["Five-year-old,"]), (["screen", "break"], ["screen-free"]), (["screen", "free"], ["screen-free"]),
          (["type", "1", "mum's"], ["type", "1", "mum's"])]
    def key(t): return re.sub(r"[.,?!]+$", "", t).lower()
    i = 0; out = []
    while i < len(ws):
        hit = None
        for frm, to in PH:
            if [key(w[0]) for w in ws[i:i + len(frm)]] == frm:
                hit = (frm, to); break
        if hit:
            frm, to = hit; grp = ws[i:i + len(frm)]
            tail = re.sub(r"^.*?([.,?!]*)$", r"\1", grp[-1][0])
            st, en = grp[0][1], grp[-1][2]; step = (en - st) / len(to)
            for k, t in enumerate(to):
                tt = t + (tail if k == len(to) - 1 and not t.endswith(",") else "")
                if k == 0 and grp[0][0][:1].islower() and t[:1].isupper() and t not in ("While",): tt = tt[0].lower() + tt[1:]
                out.append([tt, st + k * step, st + (k + 1) * step])
            i += len(frm)
        else:
            out.append(ws[i]); i += 1
    ws = out
    # game name as one unbreakable unit
    out = []; i = 0
    while i < len(ws):
        if [re.sub(r"[^A-Za-z']", "", w[0]) for w in ws[i:i + 5]] == ["What's", "the", "Time", "Mr", "Wolf"]:
            out.append(["What's the Time Mr Wolf" + re.sub(r"^.*?([.,?!]*)$", r"\1", ws[i + 4][0]), ws[i][1], ws[i + 4][2]]); i += 5
        else:
            out.append(ws[i]); i += 1
    for k in range(len(out) - 1):
        if out[k][0] == "$19.95" and out[k+1][0].lower().startswith("link"): out[k][0] = "$19.95."
    # sentence case inside sentences
    KEEP = {"I", "Christmas", "Mr", "Wolf"}
    for k in range(1, len(out)):
        t = out[k][0]
        if t[:1].isupper() and not re.search(r"[.?!]$", out[k-1][0]) and not t.startswith("What's the Time") and re.sub(r"[^A-Za-z]", "", t) not in KEEP:
            out[k][0] = t[0].lower() + t[1:]
    return out

def chunks(ws, maxw=4, maxc=24):
    out, cur = [], []
    for i, w in enumerate(ws):
        if cur:
            prev = cur[-1]
            clen = len(" ".join(x[0] for x in cur + [w]))
            brk = (len(cur) >= maxw or clen > maxc or re.search(r"[.,?!]$", prev[0]) or w[1] - prev[2] > 0.45)
            if w[0].lower().startswith("game") and prev[0].startswith("What's the Time"): brk = False
            if re.search(r"[.?!]$", w[0]) and len(w[0]) <= 7 and not re.search(r"[.,?!]$", prev[0]) and len(cur) <= maxw: brk = False
            if prev[0] in ("the", "my", "to") and not re.search(r"[.,?!]$", prev[0]): brk = brk and (len(cur) >= maxw + 1 or clen > maxc + 6)
            if brk: out.append(cur); cur = []
        cur.append(w)
    if cur: out.append(cur)
    return out

def ts(t):
    h = int(t // 3600); mi = int(t % 3600 // 60); s = t % 60
    return f"{h}:{mi:02d}:{s:05.2f}"

HDR = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Fredoka,80,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,5,2,5,90,220,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

report = {}
for n in names:
    src = os.path.join(fin, n + ".mp4")
    ws = clean(words_of(src)); cs = chunks(ws)
    lines = []
    for i, c in enumerate(cs):
        st = c[0][1]; en = c[-1][2] + 0.25
        if i + 1 < len(cs): en = min(max(en, c[-1][2]), cs[i + 1][0][1])
        txt = " ".join(w[0] for w in c)
        txt = re.sub(r"[.,]+$", "", txt)
        txt = txt[0].upper() + txt[1:]
        # centre-left of the right-hand button column: x=490 (shifted left of centre), y=70% down
        lines.append(f"Dialogue: 0,{ts(st)},{ts(en)},Cap,,0,0,0,,{{\\an5\\pos(470,1344)}}{txt}")
    ass = os.path.join(work, n + ".ass"); open(ass, "w").write(HDR + "\n".join(lines) + "\n")
    out = os.path.join(fin, n + "_captions.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", f"subtitles={ass}:fontsdir=/home/user/ugc-editor/fonts",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", out], check=True)
    report[n] = [" ".join(w[0] for w in c) for c in cs]
    print("==", n); print(" | ".join(report[n]))
