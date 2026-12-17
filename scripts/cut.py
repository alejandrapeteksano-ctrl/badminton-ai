"""Badminton match cutter. Python 3.9+, FFmpeg with drawtext, FFprobe."""
import argparse, csv, json, os, re, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT/'config.json').read_text(encoding='utf-8-sig'))

def tool(name):
    local = ROOT/'bin'/(name+('.exe' if os.name=='nt' else ''))
    return str(local) if local.is_file() else os.getenv(name.upper()) or shutil.which(name)

def probe(path):
    data = json.loads(subprocess.check_output([tool('ffprobe'),'-v','error','-show_streams','-show_format','-of','json',str(path)]))
    v = next(x for x in data['streams'] if x['codec_type']=='video')
    w,h = v['width'],v['height']
    if any(int(d.get('rotation',0))%180 for d in v.get('side_data_list',[])):
        w,h=h,w
    return float(data['format']['duration']),w,h,any(x['codec_type']=='audio' for x in data['streams'])

def ff(*args):
    subprocess.run([tool('ffmpeg'),'-nostdin','-v','error','-xerror','-n',*map(str,args)],check=True)

def validate_score(value):
    if not isinstance(value,list) or len(value)!=2 or any(type(n)!=int or n<0 for n in value):
        raise ValueError('Score must be [A,B], both nonnegative integers')
    return tuple(value)

def label(score,partial):
    return ('REC ' if partial else '')+f'A {score[0]} - {score[1]} B'

def plan(data,duration):
    """Use the next observed serve only across an uninterrupted same-game boundary."""
    pad=CFG['padding']
    if pad!=0.5: raise ValueError('Full-match mode requires 0.5 seconds of padding')
    rows=data['rallies']
    if not rows: raise ValueError('No rallies')
    result=[]
    score=(0,0)
    partial=True
    end=0
    game=1
    for i,r in enumerate(rows):
        a,b=float(r['start_sec']),float(r['end_sec'])
        if not end<=a<b<=duration+0.001:
            raise ValueError(f'Rally {i+1}: check overlap, order and duration')
        end=b
        server=r.get('server')
        winner=r.get('winner')
        status=r.get('status','point')
        if server not in ('A','B',None) or winner not in ('A','B',None) or status not in ('point','let','unclear'):
            raise ValueError(f'Rally {i+1}: invalid team or status')
        if i and r.get('new_game'): game+=1
        if i==0 or r.get('new_game') or r.get('gap_before'):
            score=(0,0)
            partial=True
        if r.get('score_before') is not None:
            score=validate_score(r['score_before'])
            partial=False
        before=label(score,partial)
        nxt=rows[i+1] if i+1<len(rows) else {}
        inferred=None
        if not (nxt.get('new_game') or nxt.get('gap_before') or nxt.get('server_uncertain')):
            inferred=nxt.get('server')
        issues=[]
        if r.get('server_uncertain'): server=None
        if not server: issues.append('server')
        if r.get('boundary_uncertain'): issues.append('timing')
        if a<pad or b+pad>duration: issues.append('short_buffer')
        if status=='let':
            if winner: raise ValueError('A let cannot have a winner')
            basis='let'
        elif status=='unclear' or (winner and inferred and winner!=inferred):
            basis='conflict' if status=='point' else 'unclear'
            winner=None
        else:
            basis='observed' if winner else ('next_serve' if inferred else 'unknown')
            winner=winner or inferred
        if winner:
            score=(score[0]+int(winner=='A'),score[1]+int(winner=='B'))
        elif status!='let':
            partial=True
            issues.append('winner')
        if (nxt.get('score_before') is not None and not partial and
                not nxt.get('new_game') and not nxt.get('gap_before') and
                validate_score(nxt['score_before'])!=score):
            raise ValueError(f'Rally {i+1}: score contradicts next checkpoint')
        after=label(score,partial)
        result.append(dict(number=i+1,game=game,serve=a,landing=b,clip_in=max(0,a-pad),clip_out=min(duration,b+pad),
            server=server or '?',winner=winner or ('LET' if status=='let' else '?'),basis=basis,
            before=before,after=after,review=','.join(issues),note=r.get('note','')))
    return result

def gaps(rows,duration):
    # Inspect even short intervals that are already inside adjacent buffers.
    start=0
    for r in rows:
        if r['serve']>start:
            yield (start,r['serve'],r['number'])
        start=r['landing']
    if start<duration: yield (start,duration,'EOF')

def draw(text,size,when='1'):
    font=''
    if os.name=='nt':
        path=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'arialbd.ttf'
        if path.exists(): font="fontfile='"+path.as_posix().replace(':',r'\:')+"':"
    return (f"drawtext={font}text='{text}':fontsize={size}:fontcolor=white:box=1:"
            f"boxcolor=black@0.74:boxborderw={max(3,size//4)}:x={size//2}:y={size//2}:enable='{when}'")

def render(src,meta,data,rows,out,clips):
    dur,w,h,audio=meta
    pos=data.get('anchor',CFG['anchor'])
    if not 0<=pos<=1: raise ValueError('anchor must be 0..1')
    square=data.get('square',CFG['square'])
    side=min(w,h)//2*2
    width=side if square else w
    size=max(10,int(min(width/23,h/14)))
    vf='scale=trunc(iw/2)*2:trunc(ih/2)*2'
    if square:
        x,y=[int((n-side)*pos/2)*2 for n in (w,h)]
        vf=f'crop={side}:{side}:{x}:{y}'
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        d=Path(tmp)
        lines=[]
        offset=0
        for r in rows:
            i=r['number']
            a,b=r['clip_in'],r['clip_out']
            event=r['landing']-a
            part=d/f'{i:04d}.mov'
            score1=f"R{i:03}   {r['before']}   SERVE {r['server']}"
            point={'A':'+1 A','B':'+1 B','LET':'LET','?':'POINT ?'}[r['winner']]
            score2=f"R{i:03}   {r['after']}   {point}"
            filters=','.join([vf,'setpts=PTS-STARTPTS',draw(score1,size,f'lt(t,{event:.6f})'),
                              draw(score2,size,f'gte(t,{event:.6f})')])
            ff('-ss',a,'-i',src,'-t',b-a,'-map','0:v:0','-map','0:a:0?','-vf',filters,
               '-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf','18',
               '-c:a','pcm_s16le',part)
            length=probe(part)[0]
            if abs(length-(b-a))>0.15: raise ValueError(f'Check duration of rally {i}')
            r['output_start']=round(offset,4)
            offset+=length
            lines.append(f'file {part.name}\n')
            if clips:
                ff('-i',part,'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',d/f'R{i:03}.mp4')
        manifest=d/'parts.txt'
        manifest.write_text(''.join(lines),encoding='ascii')
        video=d/'match.mp4'
        ff('-f','concat','-safe','1','-i',manifest,'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',video)
        actual,ow,oh,sound=probe(video)
        if abs(actual-offset)>0.4+0.01*len(rows) or audio!=sound or (square and ow!=oh):
            raise ValueError('Output verification failed')
        ff('-i',video,'-f','null','-')
        for f in d.glob('*.mp4'): f.rename(out/f.name)
        print(out/'match.mp4',actual,ow,oh,sound)

def inspect(src,meta,out,args):
    """Scan complete file, a single time window, or a burst of native frames."""
    dur=meta[0]
    start=0 if args.scan else args.review if args.review is not None else args.sheet
    if not (0<=start<dur and 0.02<=args.step<=1):
        raise ValueError('Check time and step (0.02..1 seconds)')
    out.mkdir(parents=True,exist_ok=True)
    if args.review is not None:
        # Keep source timestamps for variable frame rate video.
        pattern=out/f'{src.stem}-frames-{start:.6f}-%04d.png'
        cmd=[tool('ffmpeg'),'-n','-nostdin','-hide_banner','-ss',str(start),'-copyts','-start_at_zero',
             '-i',str(src),'-an','-vf',f'trim=end={start+1:.9f},showinfo=checksum=0',
             '-fps_mode','passthrough',str(pattern)]
        log=subprocess.run(cmd,stderr=subprocess.PIPE)
        msg=log.stderr.decode(errors='replace')
        if log.returncode: raise RuntimeError(msg[-1200:])
        pts=re.findall(r'\bn:\s*(\d+).*?pts_time:\s*(\S+)',msg)
        if not pts: raise ValueError('No review frames')
        if not Path(str(pattern).replace('%04d',f'{len(pts):04d}')).is_file():
            raise ValueError('Frame count mismatch')
        (out/f'{src.stem}-pts-{start:.6f}.csv').write_text('index,source_seconds\n'+
            ''.join(f'{int(i)+1},{t}\n' for i,t in pts),encoding='utf8')
        return
    name=out/f'{src.stem}-{start:.6f}-{args.step:g}-%05d.jpg'
    vf=(f'fps=1/{args.step}:round=up,scale=320:304:force_original_aspect_ratio=decrease,'
        'pad=320:304:(ow-iw)/2:(oh-ih)/2,tile=5x6')
    limit=[] if args.scan else ['-frames:v','1']
    ff('-ss',start,'-i',src,*limit,'-an','-vf',vf,'-fps_mode','passthrough','-q:v','2',name)
    print(name,'seconds per sheet',30*args.step)

def run():
    p=argparse.ArgumentParser()
    p.add_argument('video',type=Path,nargs='?')
    p.add_argument('--out',type=Path)
    p.add_argument('--rallies',type=Path)
    group=p.add_mutually_exclusive_group()
    group.add_argument('--scan',action='store_true')
    group.add_argument('--sheet',type=float)
    group.add_argument('--review',type=float)
    p.add_argument('--step',type=float,default=0.25)
    p.add_argument('--clips',action='store_true')
    p.add_argument('--plan-only',action='store_true')
    args=p.parse_args()
    for name in ('ffmpeg','ffprobe'):
        if not tool(name): p.error(f'Install {name} in PATH or bin/')
        print(subprocess.check_output([tool(name),'-version']).splitlines()[0])
    if not args.video: return
    src=args.video.resolve(strict=True)
    meta=probe(src)
    print('seconds, width, height, audio:',meta)
    out=(args.out or src.parent/'rally-output'/src.stem).resolve()
    if args.scan or args.sheet is not None or args.review is not None:
        inspect(src,meta,out,args)
    if args.rallies:
        data=json.loads(args.rallies.read_text(encoding='utf-8-sig'))
        rows=plan(data,meta[0])
        out.mkdir(parents=True,exist_ok=True)
        if any((out/name).exists() for name in ('match.mp4','score.csv','match.json','gaps.csv')) or (args.clips and any(out.glob('R*.mp4'))):
            raise FileExistsError('Choose a fresh output directory')
        if not args.plan_only: render(src,meta,data,rows,out,args.clips)
        with (out/'match.json').open('x',encoding='utf8') as f:
            json.dump(dict(source=src.name,rallies=rows),f,ensure_ascii=False,indent=2)
        with (out/'score.csv').open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=rows[0].keys())
            writer.writeheader()
            for row in rows:
                note=str(row['note'])
                writer.writerow(dict(row,note="'"+note if note.lstrip().startswith(('=','+','-','@')) else note))
        with (out/'gaps.csv').open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            w.writerow(['from_sec','to_sec','before_rally'])
            w.writerows(gaps(rows,meta[0]))
        print(len(rows),'rallies. Review:',[r['number'] for r in rows if r['review']])
if __name__=='__main__':
    run()
