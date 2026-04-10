from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class NoteDetailPayload:
    note_id: str
    url: str
    title: str
    author: str
    publish_time: str
    text_content: str
    images: List[Dict[str, Any]] = field(default_factory=list)
    top_comments: List[Dict[str, Any]] = field(default_factory=list)
    note_stats: Dict[str, Any] = field(default_factory=dict)
    source_mode: str = "api"


@dataclass
class ApiSearchResponse:
    query: str
    notes: List[Dict[str, Any]]
