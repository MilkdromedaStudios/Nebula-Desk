"""Writes the Windows version resource that PyInstaller puts in NebulaDesk.exe.

Antivirus engines are far more suspicious of an executable that doesn't say
what it is or who made it, so the build always includes this.

    python tools/version_info.py build/version_info.txt
"""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPANY = "Milkdromeda Studios"
PRODUCT = "Nebula Desk"


def version():
    text = (ROOT / "nebula" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"(\d+)\.(\d+)\.(\d+)"', text).groups()


def render(parts):
    dotted = ".".join(parts)
    nums = ", ".join(parts + ("0",))
    strings = {
        "CompanyName": COMPANY,
        "FileDescription": PRODUCT,
        "FileVersion": dotted,
        "InternalName": "NebulaDesk",
        "LegalCopyright": f"Copyright (c) 2026 {COMPANY}. MIT License.",
        "OriginalFilename": "NebulaDesk.exe",
        "ProductName": PRODUCT,
        "ProductVersion": dotted,
    }
    table = ",\n".join(f"          StringStruct({k!r}, {v!r})" for k, v in strings.items())
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({nums}), prodvers=({nums}), mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
{table}
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "build/version_info.txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(version()), encoding="utf-8")
    print(f"Wrote {out} for {PRODUCT} {'.'.join(version())}")
