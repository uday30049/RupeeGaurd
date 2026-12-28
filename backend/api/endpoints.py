
import logging
from pathlib import Path
from typing import Optional, Literal
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import quote

from bson import ObjectId
from bson.binary import Binary
from pypdf import PdfReader

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    HTTPException,
)
from fastapi.responses import StreamingResponse
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel

from backend.database import mongodb
from backend.services.insights_service import get_personal_insights
from backend.services.extraction_service import (
    extract_information,
    extract_text_from_image,
)
from backend.services.qa_service import answer_question
from backend.services.relationship_service import (
    create_relationships_for_record,
)
from backend.services.action_service import (
    get_actions,
    get_action,
    confirm_action,
    dismiss_action,
    complete_action,
)
from backend.services.action_extraction_service import (
    extract_actions_for_record,
)


logger = logging.getLogger(__name__)

router = APIRouter()

MAX_UPLOAD_SIZE = 10 * 1024 * 1024

ALLOWED_IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class CreateSourceRequest(BaseModel):
    title: str
    content: str


class ReviewRecordRequest(BaseModel):
    action: Literal["confirm", "reject", "edit"]
    title: Optional[str] = None
    attributes: Optional[dict] = None


class AskRequest(BaseModel):
    question: str


# --------------------------------------------------
# SOURCE PROCESSING HELPER
# --------------------------------------------------

async def save_extracted_record(
    source_id,
    extracted_data,
    detect_relationships: bool = True
):
    record_document = {
        "source_id": source_id,
        "type": extracted_data["type"],
        "title": extracted_data["title"],
        "status": extracted_data["status"],
        "verification_status": "pending",
        "attributes": extracted_data["attributes"],
        "uncertain_fields": extracted_data["uncertain_fields"],
        "created_at": datetime.now(timezone.utc)
    }

    record_result = await mongodb.db["records"].insert_one(
        record_document
    )

    record_id = record_result.inserted_id

    await mongodb.db["sources"].update_one(
        {"_id": source_id},
        {"$set": {"status": "processed"}}
    )

    if detect_relationships:
        try:
            relationship_result = await create_relationships_for_record(
                str(record_id)
            )

            logger.info(
                "Relationship detection completed for record %s: %s",
                record_id,
                relationship_result
            )

        except Exception:
            logger.exception(
                "Relationship detection failed for record %s",
                record_id
            )
    else:
        logger.info(
            "Relationship detection deferred for record %s",
            record_id
        )

    return record_id


# --------------------------------------------------
# CREATE SOURCE API - TEXT NOTES
# --------------------------------------------------

@router.post("/sources")
async def create_source(request: CreateSourceRequest):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    title = request.title.strip()
    content = request.content.strip()

    if not title or not content:
        raise HTTPException(
            status_code=400,
            detail="Title and content cannot be empty."
        )

    source_document = {
        "type": "note",
        "title": title,
        "content": content,
        "status": "received",
        "created_at": datetime.now(timezone.utc)
    }

    try:
        source_result = await mongodb.db["sources"].insert_one(
            source_document
        )

        source_id = source_result.inserted_id

        logger.info(
            "Source saved successfully: %s",
            source_id
        )

        try:
            extracted_data = await extract_information(content)

            record_id = await save_extracted_record(
                source_id,
                extracted_data
            )

            logger.info(
                "Extracted record saved: %s",
                record_id
            )

            return {
                "status": "success",
                "message": "Note saved and information extracted.",
                "source_id": str(source_id),
                "record_id": str(record_id),
                "extraction": extracted_data,
                "verification_status": "pending"
            }

        except Exception as extraction_error:

            logger.exception(
                "Extraction failed for source: %s",
                source_id
            )

            await mongodb.db["sources"].update_one(
                {"_id": source_id},
                {"$set": {"status": "extraction_failed"}}
            )

            return {
                "status": "partial_success",
                "message": "Note saved, but information extraction failed.",
                "source_id": str(source_id),
                "extraction_error": str(extraction_error)
            }

    except Exception as error:

        logger.exception("Failed to create source")

        raise HTTPException(
            status_code=500,
            detail="Failed to save source."
        ) from error


# --------------------------------------------------
# PERSONAL INSIGHTS API
# --------------------------------------------------

@router.get("/insights")
async def retrieve_personal_insights():

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        result = await get_personal_insights()

        return jsonable_encoder(result)

    except Exception as error:

        logger.exception(
            "Failed to generate personal insights."
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to generate personal insights."
        ) from error


# --------------------------------------------------
# UPLOAD PDF / IMAGE API
# --------------------------------------------------

@router.post("/sources/upload")
async def upload_source(file: UploadFile = File(...)):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Please select a file."
        )

    filename = Path(file.filename).name
    extension = Path(filename).suffix.lower()

    if extension != ".pdf" and extension not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, JPG, JPEG, PNG and WEBP files are supported."
        )

    try:
        file_bytes = await file.read(MAX_UPLOAD_SIZE + 1)

        if not file_bytes:
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is empty."
            )

        if len(file_bytes) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File size must not exceed 10 MB."
            )

        if extension == ".pdf":

            if not file_bytes.startswith(b"%PDF"):
                raise HTTPException(
                    status_code=400,
                    detail="The uploaded file is not a valid PDF."
                )

            content_type = "application/pdf"

            try:
                pdf_reader = PdfReader(
                    BytesIO(file_bytes)
                )

                if pdf_reader.is_encrypted:
                    raise HTTPException(
                        status_code=400,
                        detail="Password-protected PDFs are not supported."
                    )

                extracted_pages = []

                for page in pdf_reader.pages:
                    page_text = page.extract_text() or ""

                    if page_text.strip():
                        extracted_pages.append(page_text.strip())

                extracted_text = "\n\n".join(extracted_pages)

            except HTTPException:
                raise

            except Exception as error:
                logger.exception("PDF reading failed")

                raise HTTPException(
                    status_code=400,
                    detail="Unable to read this PDF."
                ) from error

            if not extracted_text.strip():
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "No selectable text was found in this PDF. "
                        "It may be a scanned document. "
                        "Scanned PDF OCR is not supported yet."
                    )
                )

        else:

            content_type = ALLOWED_IMAGE_TYPES[extension]

            valid_image = False

            if extension in {".jpg", ".jpeg"}:
                valid_image = file_bytes.startswith(b"\xff\xd8\xff")

            elif extension == ".png":
                valid_image = file_bytes.startswith(
                    b"\x89PNG\r\n\x1a\n"
                )

            elif extension == ".webp":
                valid_image = (
                    file_bytes.startswith(b"RIFF")
                    and file_bytes[8:12] == b"WEBP"
                )

            if not valid_image:
                raise HTTPException(
                    status_code=400,
                    detail="The uploaded image file is invalid."
                )

            extracted_text = await extract_text_from_image(
                file_bytes,
                content_type
            )

        if not extracted_text.strip():
            raise HTTPException(
                status_code=422,
                detail="No readable information was found in this file."
            )

        source_document = {
            "type": "file",
            "title": filename,
            "content": extracted_text,
            "file_name": filename,
            "content_type": content_type,
            "file_size": len(file_bytes),
            "file_data": Binary(file_bytes),
            "status": "received",
            "created_at": datetime.now(timezone.utc)
        }

        source_result = await mongodb.db["sources"].insert_one(
            source_document
        )

        source_id = source_result.inserted_id

        logger.info(
            "Uploaded source saved: %s",
            source_id
        )

        try:
            extracted_data = await extract_information(
                extracted_text
            )

            record_id = await save_extracted_record(
                source_id,
                extracted_data
            )

            return {
                "status": "success",
                "message": "File uploaded and information extracted.",
                "source_id": str(source_id),
                "record_id": str(record_id),
                "file_name": filename,
                "extraction": extracted_data,
                "verification_status": "pending"
            }

        except Exception as extraction_error:

            logger.exception(
                "Information extraction failed for uploaded source: %s",
                source_id
            )

            await mongodb.db["sources"].update_one(
                {"_id": source_id},
                {"$set": {"status": "extraction_failed"}}
            )

            return {
                "status": "partial_success",
                "message": (
                    "File uploaded, but structured information extraction failed."
                ),
                "source_id": str(source_id),
                "file_name": filename,
                "extraction_error": str(extraction_error)
            }

    except HTTPException:
        raise

    except Exception as error:

        logger.exception("File upload failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to upload and process the file."
        ) from error

    finally:
        await file.close()


# --------------------------------------------------
# DOWNLOAD ORIGINAL SOURCE FILE
# --------------------------------------------------

@router.get("/sources/{source_id}/file")
async def get_source_file(source_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        object_id = ObjectId(source_id)

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid source ID."
        )

    source = await mongodb.db["sources"].find_one(
        {
            "_id": object_id,
            "file_data": {"$exists": True}
        }
    )

    if source is None:
        raise HTTPException(
            status_code=404,
            detail="Uploaded file not found."
        )

    filename = source.get("file_name", "download")
    content_type = source.get(
        "content_type",
        "application/octet-stream"
    )

    encoded_filename = quote(filename)

    return StreamingResponse(
        BytesIO(bytes(source["file_data"])),
        media_type=content_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{encoded_filename}"
            )
        }
    )


# --------------------------------------------------
# GET RECORDS API
# --------------------------------------------------

@router.get("/records")
async def get_records():

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        records = await mongodb.db["records"].find().sort(
            "created_at",
            -1
        ).to_list(length=100)

        for record in records:
            record["_id"] = str(record["_id"])

            if record.get("source_id"):
                record["source_id"] = str(record["source_id"])

        return {
            "status": "success",
            "count": len(records),
            "records": jsonable_encoder(records)
        }

    except Exception as error:

        logger.exception("Failed to retrieve records")

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve records."
        ) from error


# --------------------------------------------------
# REVIEW RECORD API
# --------------------------------------------------

@router.patch("/records/{record_id}/review")
async def review_record(
    record_id: str,
    request: ReviewRecordRequest
):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        object_id = ObjectId(record_id)

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid record ID."
        )

    record = await mongodb.db["records"].find_one(
        {"_id": object_id}
    )

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Record not found."
        )

    update_data = {}

    if request.action == "confirm":

        update_data = {
            "verification_status": "confirmed",
            "reviewed_at": datetime.now(timezone.utc)
        }

    elif request.action == "reject":

        update_data = {
            "verification_status": "rejected",
            "reviewed_at": datetime.now(timezone.utc)
        }

    elif request.action == "edit":

        if request.title is None and request.attributes is None:
            raise HTTPException(
                status_code=400,
                detail="Provide a title or attributes to edit."
            )

        if request.title is not None:

            title = request.title.strip()

            if not title:
                raise HTTPException(
                    status_code=400,
                    detail="Title cannot be empty."
                )

            update_data["title"] = title

        if request.attributes is not None:
            update_data["attributes"] = request.attributes

        update_data["verification_status"] = "pending"
        update_data["updated_at"] = datetime.now(timezone.utc)

    try:
        await mongodb.db["records"].update_one(
            {"_id": object_id},
            {"$set": update_data}
        )

        updated_record = await mongodb.db["records"].find_one(
            {"_id": object_id}
        )

        updated_record["_id"] = str(updated_record["_id"])

        if updated_record.get("source_id"):
            updated_record["source_id"] = str(
                updated_record["source_id"]
            )

        return {
            "status": "success",
            "message": f"Record {request.action} successful.",
            "record": jsonable_encoder(updated_record)
        }

    except Exception as error:

        logger.exception(
            "Failed to review record: %s",
            record_id
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to update record."
        ) from error


# --------------------------------------------------
# GET SUGGESTED RELATIONSHIPS API
# --------------------------------------------------

@router.get("/relationships")
async def get_relationships():

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        relationships = await mongodb.db["relationships"].find(
            {"status": "suggested"}
        ).sort(
            "created_at",
            -1
        ).limit(100).to_list(length=100)

        record_ids = set()

        for relationship in relationships:

            record_a_id = relationship.get("record_a_id")
            record_b_id = relationship.get("record_b_id")

            if isinstance(record_a_id, ObjectId):
                record_ids.add(record_a_id)

            if isinstance(record_b_id, ObjectId):
                record_ids.add(record_b_id)

        records = await mongodb.db["records"].find(
            {
                "_id": {"$in": list(record_ids)},
                "verification_status": {"$ne": "rejected"}
            }
        ).to_list(length=200)

        records_by_id = {
            str(record["_id"]): record
            for record in records
        }

        results = []

        for relationship in relationships:

            record_a_id = relationship.get("record_a_id")
            record_b_id = relationship.get("record_b_id")

            record_a = records_by_id.get(str(record_a_id))
            record_b = records_by_id.get(str(record_b_id))

            if record_a is None or record_b is None:
                continue

            relationship_data = {
                "id": str(relationship["_id"]),
                "relationship_type": relationship.get(
                    "relationship_type"
                ),
                "description": relationship.get("description"),
                "evidence": relationship.get("evidence"),
                "confidence": relationship.get("confidence"),
                "status": relationship.get("status"),
                "created_at": relationship.get("created_at"),
                "record_a": {
                    "id": str(record_a["_id"]),
                    "title": record_a.get("title"),
                    "type": record_a.get("type"),
                    "verification_status": record_a.get(
                        "verification_status"
                    )
                },
                "record_b": {
                    "id": str(record_b["_id"]),
                    "title": record_b.get("title"),
                    "type": record_b.get("type"),
                    "verification_status": record_b.get(
                        "verification_status"
                    )
                }
            }

            results.append(
                jsonable_encoder(relationship_data)
            )

        return {
            "status": "success",
            "count": len(results),
            "relationships": results
        }

    except Exception as error:

        logger.exception("Failed to retrieve relationships")

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve relationships."
        ) from error


# --------------------------------------------------
# CONFIRM RELATIONSHIP API
# --------------------------------------------------

@router.patch("/relationships/{relationship_id}/confirm")
async def confirm_relationship(relationship_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        object_id = ObjectId(relationship_id)

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid relationship ID."
        )

    try:
        result = await mongodb.db["relationships"].update_one(
            {
                "_id": object_id,
                "status": "suggested"
            },
            {
                "$set": {
                    "status": "confirmed",
                    "reviewed_at": datetime.now(timezone.utc)
                }
            }
        )

        if result.matched_count == 0:

            existing = await mongodb.db["relationships"].find_one(
                {"_id": object_id}
            )

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Relationship not found."
                )

            raise HTTPException(
                status_code=409,
                detail="This relationship has already been reviewed."
            )

        relationship = await mongodb.db["relationships"].find_one(
            {"_id": object_id}
        )

        relationship["_id"] = str(relationship["_id"])
        relationship["record_a_id"] = str(
            relationship["record_a_id"]
        )
        relationship["record_b_id"] = str(
            relationship["record_b_id"]
        )

        return {
            "status": "success",
            "message": "Relationship confirmed successfully.",
            "relationship": jsonable_encoder(relationship)
        }

    except HTTPException:
        raise

    except Exception as error:

        logger.exception(
            "Failed to confirm relationship: %s",
            relationship_id
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to confirm relationship."
        ) from error


# --------------------------------------------------
# REJECT RELATIONSHIP API
# --------------------------------------------------

@router.patch("/relationships/{relationship_id}/reject")
async def reject_relationship(relationship_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        object_id = ObjectId(relationship_id)

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid relationship ID."
        )

    try:
        result = await mongodb.db["relationships"].update_one(
            {
                "_id": object_id,
                "status": "suggested"
            },
            {
                "$set": {
                    "status": "rejected",
                    "reviewed_at": datetime.now(timezone.utc)
                }
            }
        )

        if result.matched_count == 0:

            existing = await mongodb.db["relationships"].find_one(
                {"_id": object_id}
            )

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Relationship not found."
                )

            raise HTTPException(
                status_code=409,
                detail="This relationship has already been reviewed."
            )

        relationship = await mongodb.db["relationships"].find_one(
            {"_id": object_id}
        )

        relationship["_id"] = str(relationship["_id"])
        relationship["record_a_id"] = str(
            relationship["record_a_id"]
        )
        relationship["record_b_id"] = str(
            relationship["record_b_id"]
        )

        return {
            "status": "success",
            "message": "Relationship rejected successfully.",
            "relationship": jsonable_encoder(relationship)
        }

    except HTTPException:
        raise

    except Exception as error:

        logger.exception(
            "Failed to reject relationship: %s",
            relationship_id
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to reject relationship."
        ) from error


# --------------------------------------------------
# ACTION CENTER API
# --------------------------------------------------

@router.get("/actions")
async def list_actions(
    status: Optional[Literal[
        "suggested",
        "pending",
        "completed",
        "dismissed",
    ]] = None,
    limit: int = 100,
):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 200."
        )

    try:
        actions = await get_actions(
            status=status,
            limit=limit,
        )

        return {
            "status": "success",
            "count": len(actions),
            "actions": jsonable_encoder(actions),
        }

    except Exception as error:
        logger.exception("Failed to retrieve actions")

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve actions."
        ) from error


@router.get("/actions/{action_id}")
async def retrieve_action(action_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        action = await get_action(action_id)

        if action is None:
            raise HTTPException(
                status_code=404,
                detail="Action not found."
            )

        return {
            "status": "success",
            "action": jsonable_encoder(action),
        }

    except HTTPException:
        raise

    except Exception as error:
        logger.exception(
            "Failed to retrieve action: %s",
            action_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve action."
        ) from error


@router.post("/actions/{action_id}/confirm")
async def approve_action(action_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        action = await confirm_action(action_id)

        if action is None:
            existing = await get_action(action_id)

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Action not found."
                )

            raise HTTPException(
                status_code=409,
                detail="This action cannot be confirmed in its current status."
            )

        return {
            "status": "success",
            "message": "Action confirmed successfully.",
            "action": jsonable_encoder(action),
        }

    except HTTPException:
        raise

    except Exception as error:
        logger.exception(
            "Failed to confirm action: %s",
            action_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to confirm action."
        ) from error


@router.post("/actions/{action_id}/dismiss")
async def reject_action(action_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        action = await dismiss_action(action_id)

        if action is None:
            existing = await get_action(action_id)

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Action not found."
                )

            raise HTTPException(
                status_code=409,
                detail="This action cannot be dismissed in its current status."
            )

        return {
            "status": "success",
            "message": "Action dismissed successfully.",
            "action": jsonable_encoder(action),
        }

    except HTTPException:
        raise

    except Exception as error:
        logger.exception(
            "Failed to dismiss action: %s",
            action_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to dismiss action."
        ) from error


@router.post("/actions/{action_id}/complete")
async def mark_action_completed(action_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        action = await complete_action(action_id)

        if action is None:
            existing = await get_action(action_id)

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Action not found."
                )

            raise HTTPException(
                status_code=409,
                detail="Only pending actions can be completed."
            )

        return {
            "status": "success",
            "message": "Action completed successfully.",
            "action": jsonable_encoder(action),
        }

    except HTTPException:
        raise

    except Exception as error:
        logger.exception(
            "Failed to complete action: %s",
            action_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to complete action."
        ) from error


# --------------------------------------------------
# AI ACTION EXTRACTION API
# --------------------------------------------------

@router.post("/records/{record_id}/extract-actions")
async def extract_record_actions(record_id: str):

    if mongodb.db is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not connected."
        )

    try:
        result = await extract_actions_for_record(record_id)

        return {
            "status": "success",
            "message": "Action extraction completed.",
            **jsonable_encoder(result),
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        logger.exception(
            "Action extraction failed for record %s",
            record_id
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to extract actions."
        ) from error


# --------------------------------------------------
# ASK PERSONAL ASSISTANT API
# --------------------------------------------------

@router.post("/ask")
async def ask_assistant(request: AskRequest):

    try:
        result = await answer_question(request.question)

        return {
            "status": "success",
            "question": request.question,
            "answer": result["answer"],
            "sources": result["sources"]
        }

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        logger.exception("Assistant question failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to process your question."
        ) from error
