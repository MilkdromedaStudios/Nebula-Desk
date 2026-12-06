"""Checks GitHub Releases for a newer Nebula Desk and installs it.

The installer is only run after its SHA-256 matches the release's
SHA256SUMS.txt. Only github.com release assets are accepted."""
import hashlib, os, subprocess, sys, tempfile
import requests
from . import __version__
from .core import pick_update, checksum_for
API="https://api.github.com/repos/MilkdromedaStudios/Nebula-Desk/releases?per_page=10"
HEADERS={"Accept":"application/vnd.github+json","User-Agent":"NebulaDesk-Updater"}

def frozen(): return bool(getattr(sys,"frozen",False))

def check(skipped=""):
    r=requests.get(API,headers=HEADERS,timeout=(8,20)); r.raise_for_status()
    return pick_update(r.json(),__version__,skipped)

def download(update,progress=lambda done,total:None):
    """Download and verify the installer; returns its local path."""
    sums=requests.get(update.checksums,headers=HEADERS,timeout=(8,20)); sums.raise_for_status()
    want=checksum_for(sums.text,"NebulaDesk-Setup-x64.exe")
    if not want: raise RuntimeError("The release has no checksum for the installer.")
    path=os.path.join(tempfile.gettempdir(),f"NebulaDesk-Setup-{update.version}.exe")
    h=hashlib.sha256(); done=0
    with requests.get(update.installer,headers=HEADERS,stream=True,timeout=(8,60)) as r:
        r.raise_for_status(); total=int(r.headers.get("content-length") or 0)
        with open(path+".part","wb") as f:
            for chunk in r.iter_content(1<<16):
                f.write(chunk); h.update(chunk); done+=len(chunk); progress(done,total)
    if h.hexdigest()!=want:
        os.remove(path+".part"); raise RuntimeError("The download didn't match its checksum, so it was discarded.")
    os.replace(path+".part",path); return path

def install(path):
    """Run the installer silently; it closes Nebula, upgrades in place and
    relaunches it. Settings and the saved API key are kept."""
    subprocess.Popen([path,"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/CLOSEAPPLICATIONS","/SP-"],close_fds=True)
