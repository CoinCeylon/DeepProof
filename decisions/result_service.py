from decisions.finalisation_store import (
    get_finalisation_record,
)

from shared.schemas import OutcomeResponse


REASON_MESSAGES = {
    "SENDER_CONFIRMED":
        "Expected sender confirmed",

    "SENDER_REJECTED":
        "Expected sender rejected",

    "THRESHOLD_MET":
        "Corroborated without direct authorisation",

    "CORROBORATION_CONFLICT":
        "Conflicting corroboration responses",

    "CORROBORATION_CONCERN":
        "A corroborator raised a concern",

    "THRESHOLD_NOT_MET":
        "Insufficient supporting corroboration",

    "NO_CORROBORATION":
        "No accepted corroboration responses",

    "AWAITING_RESPONSES":
        "Awaiting responses",
}


def build_result_response(
    record: dict,
) -> dict:

    reason_code = record["reasonCode"]

    response = {
        "requestId": record["requestId"],
        "outcome": record["outcome"],
        "reason": REASON_MESSAGES[reason_code],
        "reasonCode": reason_code,
        "policyVersion": record["policyVersion"],
        "isFinal": record["isFinal"],
    }

    return OutcomeResponse.model_validate(
        response
    ).model_dump(mode="json")


def get_request_result(
    *,
    request_service,
    request_id: str,
    authenticated_user_id: str,
    finalise_callback,
    connection,
) -> dict:

    request = request_service.get_request(
        request_id,
        connection=connection,
    )

    if request is None:
        raise ValueError("REQUEST_NOT_FOUND")

    if authenticated_user_id not in (
        request["requesterId"],
        request["expectedSenderId"],
    ):
        raise ValueError("ACCESS_DENIED")

    record = get_finalisation_record(
        request_id,
        connection=connection,
    )

    if record is None:

        record = finalise_callback(
            request_id=request_id,
            connection=connection,
        )

    if record["requestId"] != request_id:
        raise ValueError(
            "RESULT_REQUEST_MISMATCH"
        )

    if (
        record["policyVersion"]
        != request["policyVersion"]
    ):
        raise ValueError(
            "POLICY_VERSION_MISMATCH"
        )

    return build_result_response(record)