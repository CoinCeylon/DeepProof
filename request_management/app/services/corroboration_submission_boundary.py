"""Person 2 boundary preparation; acceptance remains Person 4's authority."""
from request_management.app.services.submission_service import create_submission_context


def prepare_corroboration_submission(*, request_id, response, proof, authenticated_user_id, authenticated_device_id):
    """Return delegation arguments, not an acceptance result.

    The router must authenticate first and validate the final Person 4 proof model.
    Capture once per HTTP submission; reuse the returned arguments on internal retry.
    """
    for value in (request_id, authenticated_user_id, authenticated_device_id):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Missing authoritative submission identity.')
    if response not in ('SUPPORTS_REQUEST', 'RAISES_CONCERN'):
        raise ValueError('Invalid corroboration response.')
    if not isinstance(proof, dict) or proof.get('request_id') != request_id or proof.get('response') != response or proof.get('action') != 'CORROBORATE':
        raise ValueError('Corroboration submission binding mismatch.')
    context = create_submission_context()
    return dict(request_id=request_id, response=response, proof=proof.copy(), authenticated_user_id=authenticated_user_id, authenticated_device_id=authenticated_device_id, submission_id=context.submission_id, received_at=context.received_at)
