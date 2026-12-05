"""Person 2 HTTP boundary; authoritative acceptance is injected at startup."""
from typing import Annotated, Literal, Protocol
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from request_management.app.services.request_api_dependencies import get_authenticated_user_id, get_authenticated_device_id
from request_management.app.services.corroboration_submission_boundary import prepare_corroboration_submission

router = APIRouter(prefix='/api/requests', tags=['Requests'])
# Independent boundary limit; reconcile with final P4/P5 middleware at integration.
MAX_BODY_BYTES = 100_000
Choice = Literal['SUPPORTS_REQUEST', 'RAISES_CONCERN']
Nonempty = Annotated[str, Field(min_length=1, max_length=256, pattern=r'\S')]
Digest = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]

class ProofInput(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    proof: Annotated[str, Field(min_length=1, max_length=87384, pattern=r'\S')]
    circle_id: Nonempty
    action: Literal['CORROBORATE']
    request_id: Nonempty
    request_hash: Digest
    challenge_id: Nonempty
    challenge_commitment: Digest
    policy_version: Annotated[int, Field(gt=0)]
    response: Choice

class SubmissionInput(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    response: Choice
    proof: ProofInput

class AcceptanceHTTPAdapter(Protocol):
    def __call__(self, **kwargs) -> Response: ...

def error(status, code):
    return HTTPException(status, detail={'code': code, 'message': code.replace('_', ' ').capitalize()})

def get_corroboration_acceptance() -> AcceptanceHTTPAdapter:
    raise error(503, 'DEPENDENCY_UNAVAILABLE')

@router.post('/{request_id}/corroborations', response_class=Response,
             responses={400:{'description':'Invalid binding'}, 401:{'description':'Authentication required'}, 413:{'description':'Body too large'}, 422:{'description':'Invalid body'}, 503:{'description':'Dependency unavailable'}},
             openapi_extra={'requestBody': {'required': True, 'content': {'application/json': {'schema': {'type': 'object', 'required': ['response', 'proof'], 'additionalProperties': False, 'properties': {'response': SubmissionInput.model_json_schema()['properties']['response'], 'proof': ProofInput.model_json_schema()}}}}}})
async def submit_corroboration(request_id: str, request: Request,
    user_id: Annotated[str, Depends(get_authenticated_user_id)],
    device_id: Annotated[str, Depends(get_authenticated_device_id)],
    accept: Annotated[AcceptanceHTTPAdapter, Depends(get_corroboration_acceptance)]):
    if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        raise error(415, 'UNSUPPORTED_MEDIA_TYPE')
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise error(413, 'BODY_TOO_LARGE')
        body.extend(chunk)
    try:
        payload = SubmissionInput.model_validate_json(bytes(body))
    except ValidationError:
        raise error(422, 'INVALID_SUBMISSION') from None
    try:
        args = prepare_corroboration_submission(request_id=request_id, response=payload.response,
            proof=payload.proof.model_dump(), authenticated_user_id=user_id, authenticated_device_id=device_id)
    except ValueError:
        raise error(400, 'INVALID_SUBMISSION_BINDING') from None
    except RuntimeError:
        raise error(503, 'SUBMISSION_CONTEXT_UNAVAILABLE') from None
    # Adapter must validate the final P4/P5 proof model, revalidate the session,
    # enforce policy, commit acceptance and map the authoritative HTTP result.
    # No local acceptance, retry, or success fabrication.
    from starlette.concurrency import run_in_threadpool
    result = await run_in_threadpool(accept, **args)
    if not isinstance(result, Response):
        raise error(503, 'INVALID_ACCEPTANCE_RESPONSE')
    return result
