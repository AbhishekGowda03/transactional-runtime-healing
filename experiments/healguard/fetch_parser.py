"""Build-time step: put the tree-sitter Python parser into the cache the library reads, so the
analysis needs no network at run time. Archive is checked against the sha256 in the release manifest.
usage: fetch_parser.py <home dir>   (run during `docker build`, which has network)"""
import hashlib, io, json, os, sys, tarfile, urllib.request
import zstandard

VERSION = "v1.14.3"
BASE = f"https://github.com/xberg-io/tree-sitter-language-pack/releases/download/{VERSION}/"
home = sys.argv[1]
cache = os.path.join(home, ".cache", "tree-sitter-language-pack", VERSION)
os.makedirs(os.path.join(cache, "libs"), exist_ok=True)
manifest_bytes = urllib.request.urlopen(BASE + "parsers.json", timeout=120).read()
manifest = json.loads(manifest_bytes)
plat = manifest["platforms"]["linux-x86_64"]
blob = urllib.request.urlopen(plat["url"], timeout=600).read()
assert hashlib.sha256(blob).hexdigest() == plat["sha256"], "checksum mismatch"
open(os.path.join(cache, "manifest.json"), "wb").write(manifest_bytes)
reader = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(blob))
with tarfile.open(fileobj=reader, mode="r|") as tar:
    for m in tar:
        if m.name == "./libtree_sitter_python.so":
            open(os.path.join(cache, "libs", "libtree_sitter_python.so"), "wb").write(tar.extractfile(m).read())
print("parser installed in", cache)