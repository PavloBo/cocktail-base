"""Фото, загруженные в админке: GET /media/<32 hex>.<jpg|png|webp>.

Имя проверяется шаблоном (никаких путей), тип берётся из расширения, которое
при загрузке выставлено по содержимому файла; nosniff не даёт браузеру гадать.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import FileResponse

router = APIRouter(tags=["media"])

MEDIA_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
MediaName = Annotated[str, Path(pattern=r"^[0-9a-f]{32}\.(?:jpg|png|webp)$")]


@router.get("/media/{name}", summary="Загруженное фото", include_in_schema=False)
def media(name: MediaName, request: Request) -> FileResponse:
    path = request.app.state.settings.media_dir / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="not_found")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[name.rsplit(".", 1)[1]],
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
        },
    )
