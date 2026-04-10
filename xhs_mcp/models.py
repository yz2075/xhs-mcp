from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class NoteUrlParts:
    note_id: str
    xsec_token: Optional[str] = None


@dataclass(frozen=True)
class ApiNoteSearchResult:
    note_id: str
    xsec_token: Optional[str]
    title: str
    liked_count: str = ""

    @property
    def url(self) -> str:
        suffix = f"?xsec_token={self.xsec_token}" if self.xsec_token else ""
        return f"https://www.xiaohongshu.com/explore/{self.note_id}{suffix}"
