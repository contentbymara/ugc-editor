import subprocess, sys, os, json
J = sys.argv[1]; plan = json.load(open(sys.argv[2]))
raw = os.path.join(J, "Raw files"); tmp = os.path.join(J, ".work", "vo"); os.makedirs(tmp, exist_ok=True)
def src(c):
    if c.startswith("VO/"): return os.path.join(J, c)
    return os.path.join(raw, c if c.endswith(".mp4") else f"20261128_{c}.mp4")
def run(a): subprocess.run(["ffmpeg","-v","error","-y"]+a, check=True)
for ad in plan:
    beats=[]
    for bi,b in enumerate(ad["beats"]):
        af,a0,a1 = b["audio"]; L = b.get("len", round(a1-a0+b.get("gap",0.25),3))
        shots = b["shots"]; used = sum(s[2] for s in shots[:-1])
        shots[-1] = shots[-1][:2]+[round(L-used,3)]+shots[-1][3:]
        parts=[]
        for si,s in enumerate(shots):
            c,st,d = s[0],s[1],s[2]; y = s[3] if len(s)>3 else "c"; bed = s[4] if len(s)>4 else ad.get("bed",0.12)
            yy = "(ih-1920)/2" if y=="c" else str(y)
            o = os.path.join(tmp,f"{ad['name']}_{bi}_{si}.mp4")
            run(["-ss",str(st),"-t",str(d),"-i",src(c),"-f","lavfi","-t",str(d),"-i","anullsrc=r=48000:cl=stereo",
                 "-filter_complex",f"[0:v]scale=1080:-2,crop=1080:1920:0:{yy},fps=30,setsar=1[v];[0:a]volume={bed},aresample=48000,aformat=channel_layouts=stereo[x];[x][1:a]amix=2:duration=longest:normalize=0,atrim=0:{d}[a]",
                 "-map","[v]","-map","[a]","-t",str(d),"-c:v","libx264","-preset","fast","-crf","18","-c:a","pcm_s16le",o.replace(".mp4",".mov")])
            parts.append(o.replace(".mp4",".mov"))
        lst=os.path.join(tmp,f"{ad['name']}_{bi}.txt"); open(lst,"w").write("".join(f"file '{p}'\n" for p in parts))
        vb=os.path.join(tmp,f"{ad['name']}_{bi}_v.mov"); run(["-f","concat","-safe","0","-i",lst,"-c","copy",vb])
        ob=os.path.join(tmp,f"{ad['name']}_{bi}.mov")
        run(["-i",vb,"-ss",str(a0),"-to",str(a1),"-i",src(af),"-filter_complex",
             f"[1:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-16:TP=-1.5,aresample=48000,adelay=40|40,apad[m];[0:a][m]amix=2:duration=first:normalize=0[a]",
             "-map","0:v","-map","[a]","-t",str(L),"-c:v","copy","-c:a","pcm_s16le",ob])
        beats.append(ob)
    lst=os.path.join(tmp,ad["name"]+".txt"); open(lst,"w").write("".join(f"file '{p}'\n" for p in beats))
    final=os.path.join(J,"Finished videos",ad["name"]+".mp4")
    run(["-f","concat","-safe","0","-i",lst,"-af","loudnorm=I=-14:TP=-1","-c:v","libx264","-preset","medium","-crf","18","-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart",final])
    d=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",final],capture_output=True,text=True).stdout.strip()
    print(ad["name"],d)
