"""Portable badminton contact sheets and verified rally export. Python 3.9+."""
import argparse, json, os, shutil, subprocess, tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
def tool(name):
    local = root / 'bin' / (name + ('.exe' if os.name == 'nt' else ''))
    return str(local) if local.is_file() else shutil.which(name) or os.getenv(name.upper())

def probe(path):
    data = json.loads(subprocess.check_output([probe_bin,'-v','error','-show_streams','-show_format','-of','json',str(path)]))
    v = next(x for x in data['streams'] if x['codec_type']=='video')
    w,h = v['width'],v['height']
    if any(int(d.get('rotation',0))%180 for d in v.get('side_data_list',[])):
        w,h=h,w
    return float(data['format']['duration']),w,h,any(x['codec_type']=='audio' for x in data['streams'])

def ff(*args):
    subprocess.run([ff_bin,'-nostdin','-v','error','-xerror','-n',*map(str,args)],check=True)

def export(src,meta):
    dur,w,h,audio=meta
    data=json.loads(args.rallies.read_text(encoding='utf-8-sig'))
    pad=data.get('padding',cfg['padding'])
    if not 0<=pad<=60: raise ValueError('padding')
    ranges=[]
    for row in data['rallies']:
        a,b=float(row['start_sec']),float(row['end_sec'])
        if not 0<=a<b<=dur+.1 or (ranges and a<ranges[-1][0]):
            raise ValueError('Invalid or unordered rally times')
        a,b=max(a-pad,0),min(b+pad,dur)
        if ranges and a<=ranges[-1][1]:
            ranges[-1][1]=max(b,ranges[-1][1])
        else: ranges.append([a,b])
    if not ranges: raise ValueError('No rallies')
    crop=data.get('square',cfg['square'])
    pos=data.get('anchor',cfg['anchor'])
    if not 0<=pos<=1: raise ValueError('anchor must be 0..1')
    side=min(w,h)//2*2
    vf='scale=trunc(iw/2)*2:trunc(ih/2)*2'
    if crop:
        x,y=[int((n-side)*pos/2)*2 for n in (w,h)]
        vf=f'crop={side}:{side}:{x}:{y}'
    final=out/(src.stem+'-highlights.mp4')
    report=final.with_suffix('.json')
    if final.exists() or report.exists(): raise FileExistsError('Choose a fresh output folder')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        d=Path(tmp)
        lines=[]
        for i,(a,b) in enumerate(ranges):
            part=d/f'{i}.mov'
            ff('-ss',a,'-i',src,'-t',b-a,'-map','0:v:0','-map','0:a:0?','-vf',vf,
               '-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf','18',
               '-c:a','pcm_s16le',part)
            lines.append(f'file {part.name}\n')
        manifest=d/'parts.txt'
        manifest.write_text(''.join(lines),encoding='ascii')
        video=d/'output.mp4'
        ff('-f','concat','-safe','1','-i',manifest,'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',video)
        actual,ow,oh,sound=probe(video)
        if abs(actual-sum(b-a for a,b in ranges))>0.4+0.1*len(ranges) or audio!=sound or (crop and ow!=oh):
            raise ValueError('Output verification failed')
        ff('-i',video,'-f','null','-')
        result=dict(input=src.name,segments=ranges,seconds=actual,size=[ow,oh],audio=sound,filter=vf)
        with report.open('x',encoding='utf8') as f: json.dump(result,f,ensure_ascii=False,indent=2)
        video.rename(final)
        print(final,result)

cfg=json.loads((root/'config.json').read_text(encoding='utf8'))
p=argparse.ArgumentParser()
p.add_argument('video',type=Path,nargs='?')
p.add_argument('--out',type=Path)
p.add_argument('--rallies',type=Path)
p.add_argument('--sheet',type=float,help='start second for 30 snapshots')
p.add_argument('--step',type=float,default=1)
args=p.parse_args()
ff_bin,probe_bin=tool('ffmpeg'),tool('ffprobe')
if not ff_bin or not probe_bin: p.error('Install FFmpeg and FFprobe in PATH or bin/')
for exe in (ff_bin,probe_bin):
    print(subprocess.check_output([exe,'-version']).splitlines()[0].decode(errors='replace'))
if args.video:
    src=args.video.resolve(strict=True)
    meta=probe(src)
    print('seconds, width, height, audio:',meta)
    out=(args.out or src.parent/'rally-output').resolve()
    if args.sheet is not None or args.rallies: out.mkdir(parents=True,exist_ok=True)
    if args.sheet is not None:
        if not (0<=args.sheet<meta[0] and 0.05<=args.step<=60): p.error('Invalid snapshot timing')
        name=out/f'{src.stem}-{args.sheet:g}-{args.step:g}.jpg'
        vf=f'fps=1/{args.step}:round=up,scale=256:240:force_original_aspect_ratio=decrease,pad=256:240:(ow-iw)/2:(oh-ih)/2,tile=5x6'
        ff('-ss',args.sheet,'-t',30*args.step,'-i',src,'-vf',vf,'-frames:v','1','-q:v','2',name)
        if not name.exists(): raise ValueError('No snapshots')
        print(name)
    if args.rallies: export(src,meta)

