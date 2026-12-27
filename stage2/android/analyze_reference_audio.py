"""Decode a supplied reference; extract bounded energy features without claiming alignment."""
import argparse, array, hashlib, json, math, subprocess, sys
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--tools",type=Path,default=Path("stage2/build/audio-tools"))
    args=parser.parse_args()
    sys.path.insert(0,str(args.tools.resolve()))
    import imageio_ffmpeg
    exe=imageio_ffmpeg.get_ffmpeg_exe()
    result=subprocess.run([exe,"-hide_banner","-i",str(args.input),"-vn","-ac","1","-ar","16000","-f","f32le","pipe:1"],capture_output=True,check=True)
    samples=array.array("f");samples.frombytes(result.stdout)
    if sys.byteorder!="little": samples.byteswap()
    features=[]
    for start in range(0,len(samples),1600):
        block=samples[start:start+1600]
        rms=math.sqrt(sum(x*x for x in block)/len(block))
        features.append({"startSeconds":start/16000,"frames":len(block),"rms":rms,"dbfs":20*math.log10(max(rms,1e-12)),"peak":max(map(abs,block))})
    report={"source":str(args.input.resolve()),"sha256":hashlib.sha256(args.input.read_bytes()).hexdigest(),"decoder":Path(exe).name,"decoderSha256":hashlib.sha256(Path(exe).read_bytes()).hexdigest(),"decodedMonoRate":16000,"decodedFrames":len(samples),"decodedSeconds":len(samples)/16000,"featureSeconds":0.1,"alignmentVerified":False,"limits":"Mixed reference only; energy does not identify either song's source position or prove original algorithm/style.","decoderMetadata":result.stderr.decode("utf-8",errors="replace"),"features":features}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("features","decoderMetadata")},ensure_ascii=False))

if __name__=="__main__":main()
