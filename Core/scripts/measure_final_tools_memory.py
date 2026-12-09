"""Offline synthetic TTS and Gaia verification allocation benchmark; not Windows RSS."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import tracemalloc
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from test_082_shared_media_artifact_contract import providers, wav
from kiro_byo.sandbox import WorkspaceSandboxBackend
from kiro_byo.specialized_speech import synthesize_speech
from kiro_byo.governance import rsi_extension
from kiro_byo.paths import use_app_home


def peak(fn):
    tracemalloc.start()
    try:
        fn()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def main():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        data=wav() + b'x'*(8*1024*1024-len(wav()))
        cfg=providers()
        sandbox=WorkspaceSandboxBackend(root)
        # Custom response allocates chunks as a real HTTP read would.
        class NetworkReply:
            def __init__(self):
                self.pos=0
                self.headers={'Content-Length':str(len(data))}
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,size):
                n=min(len(data)-self.pos,size)
                block=memoryview(data)[self.pos:self.pos+n].tobytes()
                self.pos+=n
                return block
        speech=peak(lambda: synthesize_speech(cfg,sandbox,'hello',voice='demo',format='wav',opener=lambda *a,**k: NetworkReply()))
        # Synthetic inert source files, never imported.
        entries={name:b'#'*(2*1024*1024) for name in rsi_extension._MANDATORY}
        manifest={'id':'gaia-evolution','api_version':1,'version':'0.0.1','files':{name:hashlib.sha256(content).hexdigest() for name,content in entries.items()}}
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            for name,content in {**entries,'manifest.json':json.dumps(manifest).encode()}.items():
                info=zipfile.ZipInfo(name); info.create_system=3; info.external_attr=0o100644<<16; z.writestr(info,content,compress_type=zipfile.ZIP_DEFLATED)
        with use_app_home(root/'home'):
            rsi_extension.install(out.getvalue())
            code_bytes=sum(map(len,entries.values()))
            gaia=peak(lambda: rsi_extension.set_enabled(True))
        print(json.dumps({'speech_bytes':len(data),'speech_peak_bytes':speech,'gaia_code_bytes':code_bytes,'gaia_enable_peak_bytes':gaia},indent=2))

if __name__=='__main__': main()
