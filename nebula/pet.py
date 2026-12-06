"""Local-only companion progress. No clock decay, penalties, or API calls."""
from dataclasses import dataclass, asdict
import json
from pathlib import Path

@dataclass
class Companion:
    name: str = "Nebula"
    xp: int = 0
    dust: int = 10
    tasks: int = 0
    pats: int = 0
    snacks: int = 0
    games: int = 0

    @classmethod
    def load(cls, path):
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(raw, dict): return cls()
            values = {}
            for k in ("xp","dust","tasks","pats","snacks","games"):
                v = raw.get(k, getattr(cls(), k))
                values[k] = min(10**9, max(0, v)) if type(v) is int else getattr(cls(), k)
            name = raw.get("name","Nebula")
            return cls(name=name.strip()[:24] or "Nebula" if isinstance(name,str) else "Nebula", **values)
        except (OSError,ValueError,TypeError): return cls()

    def save(self,path):
        path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self),ensure_ascii=False,indent=2),encoding="utf-8")
        tmp.replace(path)

    @property
    def level(self): return 1 + self.xp // 50
    @property
    def stage(self):
        return "Celestial" if self.level>=30 else "Nova" if self.level>=15 else "Comet" if self.level>=5 else "Spark"
    @property
    def progress(self): return self.xp % 50
    @property
    def palette(self):
        return {"Spark":("#b9a7ff","#7963e8"),"Comet":("#a6e7ff","#4686ec"),
                "Nova":("#f9c3f3","#af65ed"),"Celestial":("#fff2b0","#efaa52")}[self.stage]

    def complete(self):
        self.tasks+=1; self.xp+=10; self.dust+=3
    def care(self,kind):
        if kind=="pet":
            self.pats+=1; return "That tickles! Thank you."
        if kind=="feed":
            self.snacks+=1
            if self.dust:
                self.dust-=1; return "Nom! A little stardust snack."
            return "A free little snack. Delicious!"
        if kind=="play":
            self.games+=1; return "Wheee! That was fun."
        raise ValueError("Unknown companion interaction")
