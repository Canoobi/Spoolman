import secrets
from datetime import datetime
from typing import Optional

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from spoolman.api.v1 import models as api_models
from spoolman.database import models
from spoolman.database.utils import SortOrder
from spoolman.exceptions import ItemNotFoundError
from spoolman import env


SORTABLE_FIELDS = ("created_at", "status")


def now_for_print_requests() -> datetime:
    return datetime.now(env.get_print_request_timezone()).replace(tzinfo=None)


def _set_status(obj: models.PrintRequest, status: str) -> None:
    """Set the status and the date that belongs to it. Setting the same status again changes nothing."""
    if obj.status == status:
        return

    now = now_for_print_requests()
    obj.status = status
    if status == "Abgelehnt":
        obj.rejected_at = now
    elif status == "Abgeschlossen":
        obj.completed_at = now
    if status in ("Offen", "In Bearbeitung", "Hergestellt", "Abgeschlossen") and obj.accepted_at is None:
        obj.accepted_at = now


def _print_request_load_options():
    return [
        selectinload(models.PrintRequest.filaments)
        .selectinload(models.PrintRequestFilament.filament)
        .selectinload(models.Filament.vendor),
        selectinload(models.PrintRequest.cost_calculation).selectinload(models.CostCalculation.printer),
        selectinload(models.PrintRequest.cost_calculation)
        .selectinload(models.CostCalculation.filament)
        .selectinload(models.Filament.vendor),
    ]


def _validate_filament_selection(
        filament_ids: list[int],
        other_filament_requested: bool,
        other_filament_description: Optional[str],
) -> None:
    if not filament_ids and not other_filament_requested:
        raise ValueError("Bitte mindestens ein Filament wählen oder 'Anderes Filament' aktivieren.")

    if other_filament_requested and not other_filament_description:
        raise ValueError("Bitte gewünschtes Filament beschreiben.")


async def _get_filaments_by_ids(db: AsyncSession, filament_ids: list[int]) -> list[models.Filament]:
    if not filament_ids:
        return []

    result = await db.execute(
        select(models.Filament).where(models.Filament.id.in_(filament_ids))
    )
    filaments = list(result.unique().scalars().all())

    if len(filaments) != len(set(filament_ids)):
        raise ValueError("Mindestens ein gewähltes Filament gibt es nicht mehr. Bitte die Seite neu laden und neu wählen.")

    return filaments


async def _set_filaments(
        db: AsyncSession,
        request_obj: models.PrintRequest,
        filament_ids: list[int],
) -> None:
    await _get_filaments_by_ids(db, filament_ids)

    await db.execute(
        delete(models.PrintRequestFilament).where(models.PrintRequestFilament.request_id == request_obj.id)
    )

    now = now_for_print_requests()
    for filament_id in sorted(set(filament_ids)):
        db.add(
            models.PrintRequestFilament(
                request_id=request_obj.id,
                filament_id=filament_id,
                created_at=now,
            )
        )


async def create_print_request(
        db: AsyncSession,
        data: api_models.PublicPrintRequestCreate,
) -> models.PrintRequest:
    _validate_filament_selection(
        filament_ids=data.filament_ids,
        other_filament_requested=data.other_filament_requested,
        other_filament_description=data.other_filament_description,
    )
    await _get_filaments_by_ids(db, data.filament_ids)

    now = now_for_print_requests()
    request_obj = models.PrintRequest(
        public_id=secrets.token_urlsafe(24),
        created_at=now,
        updated_at=None,

        requester_name=data.requester_name,
        requester_contact=data.requester_contact,

        delivery_type=data.delivery_type,
        delivery_details=data.delivery_details,

        title=data.title,
        description=data.description,

        makerworld_url=data.makerworld_url,
        additional_links_text=data.additional_links_text,

        wanted_date=data.wanted_date,
        priority=data.priority,

        other_filament_requested=data.other_filament_requested,
        other_filament_description=data.other_filament_description,

        color_assignment=data.color_assignment,
        comment=data.comment,

        status="Angefragt",

        accepted_at=None,
        rejected_at=None,
        completed_at=None,

        rejection_reason=None,
        internal_notes=None,
    )

    db.add(request_obj)
    await db.flush()

    await _set_filaments(db, request_obj, data.filament_ids)

    await db.commit()
    await db.refresh(request_obj)

    return await get_print_request(db, request_obj.id)


async def get_print_request(db: AsyncSession, request_id: int) -> models.PrintRequest:
    result = await db.execute(
        select(models.PrintRequest)
        .where(models.PrintRequest.id == request_id)
        .options(*_print_request_load_options())
    )
    obj = result.scalar_one_or_none()
    if obj is None:
        raise ItemNotFoundError(f"Print request with ID {request_id} was not found.")
    return obj


async def get_print_request_by_public_id(db: AsyncSession, public_id: str) -> models.PrintRequest:
    result = await db.execute(
        select(models.PrintRequest)
        .where(models.PrintRequest.public_id == public_id)
        .options(*_print_request_load_options())
    )
    obj = result.scalar_one_or_none()
    if obj is None:
        raise ItemNotFoundError(f"Print request with public ID {public_id} was not found.")
    return obj


async def list_open_print_requests_for_requester(
        db: AsyncSession,
        requester_name: str,
) -> list[models.PrintRequest]:
    result = await db.execute(
        select(models.PrintRequest)
        .where(models.PrintRequest.requester_name == requester_name)
        .where(models.PrintRequest.status.notin_(["Abgeschlossen", "Abgelehnt"]))
        .options(*_print_request_load_options())
        .order_by(models.PrintRequest.created_at.desc())
    )
    return list(result.scalars().unique().all())


async def list_billed_print_requests_for_requester(
        db: AsyncSession,
        requester_name: str,
) -> list[models.PrintRequest]:
    result = await db.execute(
        select(models.PrintRequest)
        .where(models.PrintRequest.requester_name == requester_name)
        .where(models.PrintRequest.cost_calculation.has())
        .options(*_print_request_load_options())
        .order_by(models.PrintRequest.updated_at.desc().nullslast(), models.PrintRequest.created_at.desc())
    )
    return list(result.scalars().unique().all())


async def list_print_requests(
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100,
        statuses: Optional[list[str]] = None,
        sort_by: Optional[dict[str, SortOrder]] = None,
) -> tuple[list[models.PrintRequest], int]:
    conditions = [models.PrintRequest.status.in_(statuses)] if statuses else []
    total_result = await db.execute(select(func.count(models.PrintRequest.id)).where(*conditions))
    total = int(total_result.scalar_one())

    order = [
        getattr(models.PrintRequest, field).asc()
        if direction == SortOrder.ASC
        else getattr(models.PrintRequest, field).desc()
        for field, direction in (sort_by or {}).items()
    ]
    result = await db.execute(
        select(models.PrintRequest)
        .where(*conditions)
        .options(*_print_request_load_options())
        .order_by(*order, models.PrintRequest.created_at.desc(), models.PrintRequest.id.desc())
        .offset(skip)
        .limit(limit)
    )
    items = list(result.scalars().unique().all())
    return items, total


async def update_print_request_public(
        db: AsyncSession,
        public_id: str,
        data: api_models.PublicPrintRequestUpdate,
) -> models.PrintRequest:
    obj = await get_print_request_by_public_id(db, public_id)

    if obj.status not in api_models.PRINT_REQUEST_PUBLIC_EDITABLE_STATUS_VALUES:
        raise ValueError("Dieser Auftrag kann nicht mehr bearbeitet werden.")

    _validate_filament_selection(
        filament_ids=data.filament_ids,
        other_filament_requested=data.other_filament_requested,
        other_filament_description=data.other_filament_description,
    )
    await _get_filaments_by_ids(db, data.filament_ids)

    obj.updated_at = now_for_print_requests()

    obj.requester_name = data.requester_name
    obj.requester_contact = data.requester_contact

    obj.delivery_type = data.delivery_type
    obj.delivery_details = data.delivery_details

    obj.title = data.title
    obj.description = data.description

    obj.makerworld_url = data.makerworld_url
    obj.additional_links_text = data.additional_links_text

    obj.wanted_date = data.wanted_date
    obj.priority = data.priority

    obj.other_filament_requested = data.other_filament_requested
    obj.other_filament_description = data.other_filament_description

    obj.color_assignment = data.color_assignment
    obj.comment = data.comment

    await _set_filaments(db, obj, data.filament_ids)

    await db.commit()
    await db.refresh(obj)
    return await get_print_request(db, obj.id)


async def add_file(
        db: AsyncSession,
        obj: models.PrintRequest,
        *,
        name: str,
        size: int,
        stored_name: str,
) -> models.PrintRequest:
    now = now_for_print_requests()
    obj.files.append(models.PrintRequestFile(created_at=now, name=name, size=size, stored_name=stored_name))
    obj.updated_at = now
    await db.commit()
    return await get_print_request(db, obj.id)


async def remove_file(
        db: AsyncSession,
        obj: models.PrintRequest,
        file: models.PrintRequestFile,
) -> models.PrintRequest:
    obj.files.remove(file)
    obj.updated_at = now_for_print_requests()
    await db.commit()
    return await get_print_request(db, obj.id)


def get_file(obj: models.PrintRequest, file_id: int) -> models.PrintRequestFile:
    for file in obj.files:
        if file.id == file_id:
            return file
    raise ItemNotFoundError(f"File with ID {file_id} was not found.")


async def update_print_request_internal(
        db: AsyncSession,
        request_id: int,
        data: api_models.PrintRequestInternalPatch,
) -> models.PrintRequest:
    obj = await get_print_request(db, request_id)

    obj.updated_at = now_for_print_requests()

    if data.requester_name is not None:
        obj.requester_name = data.requester_name
    if data.requester_contact is not None:
        obj.requester_contact = data.requester_contact

    if data.delivery_type is not None:
        obj.delivery_type = data.delivery_type
    if data.delivery_details is not None:
        obj.delivery_details = data.delivery_details

    if data.title is not None:
        obj.title = data.title
    if data.description is not None:
        obj.description = data.description

    if data.makerworld_url is not None:
        obj.makerworld_url = data.makerworld_url
    if data.additional_links_text is not None:
        obj.additional_links_text = data.additional_links_text

    if data.wanted_date is not None:
        obj.wanted_date = data.wanted_date
    if data.priority is not None:
        obj.priority = data.priority

    if data.other_filament_requested is not None:
        obj.other_filament_requested = data.other_filament_requested
    if data.other_filament_description is not None:
        obj.other_filament_description = data.other_filament_description

    if data.color_assignment is not None:
        obj.color_assignment = data.color_assignment
    if data.comment is not None:
        obj.comment = data.comment

    if data.internal_notes is not None:
        obj.internal_notes = data.internal_notes

    if data.rejection_reason is not None:
        obj.rejection_reason = data.rejection_reason

    if data.filament_ids is not None:
        _validate_filament_selection(
            filament_ids=data.filament_ids,
            other_filament_requested=(
                data.other_filament_requested
                if data.other_filament_requested is not None
                else obj.other_filament_requested
            ),
            other_filament_description=(
                data.other_filament_description
                if data.other_filament_description is not None
                else obj.other_filament_description
            ),
        )
        await _set_filaments(db, obj, data.filament_ids)

    if data.status is not None:
        _set_status(obj, data.status)

    await db.commit()
    await db.refresh(obj)
    return await get_print_request(db, obj.id)


async def accept_print_request(db: AsyncSession, request_id: int) -> models.PrintRequest:
    obj = await get_print_request(db, request_id)

    obj.updated_at = now_for_print_requests()
    _set_status(obj, "Offen")

    await db.commit()
    await db.refresh(obj)
    return await get_print_request(db, obj.id)


async def reject_print_request(
        db: AsyncSession,
        request_id: int,
        rejection_reason: Optional[str] = None,
) -> models.PrintRequest:
    obj = await get_print_request(db, request_id)

    obj.updated_at = now_for_print_requests()
    _set_status(obj, "Abgelehnt")
    if rejection_reason is not None:
        obj.rejection_reason = rejection_reason

    await db.commit()
    await db.refresh(obj)
    return await get_print_request(db, obj.id)
