"""
app/api/documents.py  —  Document CRUD routes.

POST   /api/v1/documents          Index / upsert a document
GET    /api/v1/documents          List all documents (paginated)
GET    /api/v1/documents/{id}     Retrieve a single document
DELETE /api/v1/documents/{id}     Soft-delete a document
"""
from flask import Blueprint, request, g

from app.core.auth       import require_auth
from app.models.document import DocumentInput
from app.services        import DocumentCRUD
from .responses          import created, ok, not_found, validation_error
from .rate_guard         import check as rate_check

documents_bp = Blueprint("documents", __name__)


@documents_bp.route("/documents", methods=["POST"])
@require_auth
def index_document():
    """Index a new document or upsert an existing one (if id is supplied)."""
    limit = rate_check("ingest")
    if limit:
        return limit

    body = request.get_json(silent=True)
    if not body:
        return validation_error(["JSON body is required"])

    inp = DocumentInput.from_dict(body)
    errs = inp.validate()
    if errs:
        return validation_error(errs)

    doc = DocumentCRUD.index(g.tenant["id"], inp)
    return created(doc)


@documents_bp.route("/documents", methods=["GET"])
@require_auth
def list_documents():
    """Return a paginated list of all live documents for the authenticated tenant."""
    page = max(1, int(request.args.get("page", 1)))
    size = min(100, max(1, int(request.args.get("size", 20))))
    result = DocumentCRUD.list_all(g.tenant["id"], page, size)
    return ok(result)


@documents_bp.route("/documents/<doc_id>", methods=["GET"])
@require_auth
def get_document(doc_id: str):
    """Retrieve a single document by ID."""
    doc = DocumentCRUD.get(g.tenant["id"], doc_id)
    if doc is None:
        return not_found("Document", doc_id)
    return ok(doc)


@documents_bp.route("/documents/<doc_id>", methods=["DELETE"])
@require_auth
def delete_document(doc_id: str):
    """Soft-delete a document. The row is retained for audit purposes."""
    limit = rate_check("ingest")
    if limit:
        return limit

    deleted = DocumentCRUD.delete(g.tenant["id"], doc_id)
    if not deleted:
        return not_found("Document", doc_id)
    return ok({"message": "Document deleted", "id": doc_id})
