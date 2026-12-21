from fastapi import APIRouter, Depends, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from spoolman import print_request_files
from spoolman.api.v1 import models as api_models
from spoolman.database import print_request as print_request_db
from spoolman.database.database import get_db_session
from spoolman.exceptions import ItemNotFoundError

router = APIRouter(prefix="/print-request", tags=["print-request"])


def _to_filament_info(filament_link) -> api_models.PrintRequestFilamentInfo:
    filament = filament_link.filament
    vendor_name = getattr(getattr(filament, "vendor", None), "name", None)
    material = getattr(filament, "material", None)
    if not isinstance(material, str): material = getattr(material, "name", None)
    display_parts = [part for part in [vendor_name, material, filament.name] if part]
    display_name = " – ".join(display_parts) if display_parts else str(filament.id)

    return api_models.PrintRequestFilamentInfo(
        id=filament.id,
        display_name=display_name,
        color_hex=filament.color_hex,
    )


def _to_response(obj) -> api_models.PrintRequestResponse:
    return api_models.PrintRequestResponse(
        id=obj.id,
        public_id=obj.public_id,
        created_at=obj.created_at,
        updated_at=obj.updated_at,
        requester_name=obj.requester_name,
        requester_contact=obj.requester_contact,
        delivery_type=obj.delivery_type,
        delivery_details=obj.delivery_details,
        title=obj.title,
        description=obj.description,
        makerworld_url=obj.makerworld_url,
        additional_links_text=obj.additional_links_text,
        wanted_date=obj.wanted_date,
        priority=obj.priority,
        other_filament_requested=obj.other_filament_requested,
        other_filament_description=obj.other_filament_description,
        color_assignment=obj.color_assignment,
        comment=obj.comment,
        status=obj.status,
        accepted_at=obj.accepted_at,
        rejected_at=obj.rejected_at,
        completed_at=obj.completed_at,
        rejection_reason=obj.rejection_reason,
        internal_notes=obj.internal_notes,
        filaments=[_to_filament_info(item) for item in obj.filaments],
        files=[api_models.PrintRequestFileInfo(id=file.id, name=file.name, size=file.size) for file in obj.files],
        cost_calculation=(
            api_models.CostCalculation.from_db(obj.cost_calculation)
            if obj.cost_calculation is not None
            else None
        ),
    )


@router.get("")
async def list_print_requests(
        response: Response,
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=500),
        db: AsyncSession = Depends(get_db_session),
):
    items, total = await print_request_db.list_print_requests(db, skip=skip, limit=limit)
    response.headers["x-total-count"] = str(total)
    return jsonable_encoder([_to_response(item) for item in items])


@router.get("/{request_id}")
async def get_print_request(
        request_id: int,
        db: AsyncSession = Depends(get_db_session),
):
    obj = await print_request_db.get_print_request(db, request_id)
    return JSONResponse(content=jsonable_encoder(_to_response(obj)))


@router.get("/{request_id}/files/{file_id}")
async def download_file(
        request_id: int,
        file_id: int,
        db: AsyncSession = Depends(get_db_session),
):
    file = print_request_db.get_file(await print_request_db.get_print_request(db, request_id), file_id)
    path = print_request_files.path_of(file.stored_name)
    if not path.is_file():
        raise ItemNotFoundError(f"File with ID {file_id} is no longer on disk.")
    # Always a download, never a page: the content comes from outside.
    return FileResponse(
        path,
        filename=file.name,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{request_id}/files/{file_id}")
async def delete_file(
        request_id: int,
        file_id: int,
        db: AsyncSession = Depends(get_db_session),
):
    """Delete a file in any status, to make room again."""
    obj = await print_request_db.get_print_request(db, request_id)
    file = print_request_db.get_file(obj, file_id)
    stored_name = file.stored_name
    obj = await print_request_db.remove_file(db, obj, file)
    print_request_files.remove(stored_name)
    return JSONResponse(content=jsonable_encoder(_to_response(obj)))


@router.patch("/{request_id}")
async def patch_print_request(
        request_id: int,
        body: api_models.PrintRequestInternalPatch,
        db: AsyncSession = Depends(get_db_session),
):
    obj = await print_request_db.update_print_request_internal(db, request_id, body)
    return JSONResponse(content=jsonable_encoder(_to_response(obj)))


@router.post("/{request_id}/accept")
async def accept_print_request(
        request_id: int,
        db: AsyncSession = Depends(get_db_session),
):
    obj = await print_request_db.accept_print_request(db, request_id)
    return JSONResponse(content=jsonable_encoder(_to_response(obj)))


@router.post("/{request_id}/reject")
async def reject_print_request(
        request_id: int,
        body: api_models.PrintRequestRejectRequest,
        db: AsyncSession = Depends(get_db_session),
):
    obj = await print_request_db.reject_print_request(db, request_id, body.rejection_reason)
    return JSONResponse(content=jsonable_encoder(_to_response(obj)))
