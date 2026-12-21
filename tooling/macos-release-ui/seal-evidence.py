import io, json, os, pathlib, sys, zipfile
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from base64 import b64encode
root=pathlib.Path(sys.argv[1])
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for name in ('subject.json','update-result.json','baseline.json','successor.png','restart-prompt.png','baseline-fail.png','screen-fail.png'):
        path=root/name
        if path.is_file() and not path.is_symlink() and path.stat().st_size<20*1024*1024:
            z.write(path,name)
key=AESGCM.generate_key(bit_length=256)
pub=serialization.load_pem_public_key(pathlib.Path('tooling/macos-release-ui/evidence-public.pem').read_bytes())
nonce=os.urandom(12)
aad=('WeekGlacier public Mac evidence '+os.environ['GITHUB_RUN_ID']).encode('ascii')
crypt=AESGCM(key).encrypt(nonce,buf.getvalue(),aad)
enc=pub.encrypt(key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=aad))
pathlib.Path(sys.argv[2]).write_text(json.dumps(dict(key=b64encode(enc).decode(),nonce=b64encode(nonce).decode(),ciphertext=b64encode(crypt).decode())),encoding='ascii')
