from pathlib import Path
import zipfile, hashlib, json
root=Path(__file__).resolve().parent
payload=(root/'policy.json').read_bytes()
manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
assert manifest['id']=='dyna'
assert manifest['sha256']==hashlib.sha256(payload).hexdigest()
with zipfile.ZipFile(root/'Dyna.zip','w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for filename,content in [('manifest.json',(root/'manifest.json').read_bytes()),('policy.json',payload)]:
        info=zipfile.ZipInfo(filename,date_time=(2026,11,15,0,0,0))
        info.create_system=3
        info.external_attr=0o100644<<16
        z.writestr(info,content,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
print('ok')
