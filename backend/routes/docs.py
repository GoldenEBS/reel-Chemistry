"""Public downloadable product documents (overview PDF/Markdown)."""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()

# Docs live in the frontend assets folder so a single command copies them
# to the CDN on deploy. Backend just serves them at /api/docs/<slug>.
DOCS_ROOT = Path("/app/frontend/assets")

DOCS = {
    "overview.pdf": {
        "path": "reel-chemistry-overview.pdf",
        "media_type": "application/pdf",
        "download_name": "Reel Chemistry — Product Overview.pdf",
    },
    "overview.md": {
        "path": "reel-chemistry-overview.md",
        "media_type": "text/markdown; charset=utf-8",
        "download_name": "Reel Chemistry — Product Overview.md",
    },
}


@router.get("/docs/{slug}")
async def get_doc(slug: str):
    """Return the branded product overview as either PDF or Markdown."""
    entry = DOCS.get(slug)
    if not entry:
        raise HTTPException(status_code=404, detail="Document not found")
    file_path = DOCS_ROOT / entry["path"]
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Document file missing on server")
    return FileResponse(
        path=str(file_path),
        media_type=entry["media_type"],
        filename=entry["download_name"],
    )
