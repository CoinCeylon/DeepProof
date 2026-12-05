"""Persistent post-commit recovery; no network calls inside SQLite transactions."""
from contextlib import closing
from app import database
from app.receipt_trigger_support import (
    ReceiptTriggerAdapter,
    ReceiptAttemptSkipped,
    classify_receipt_failure,
)
from app.cardano_client import CardanoResponseError


def initialize_recovery_table(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS receipt_recovery (
        request_id TEXT PRIMARY KEY REFERENCES finalisations(request_id),
        state TEXT NOT NULL CHECK(state IN ('IN_PROGRESS','RETRY','BLOCKED','COMPLETE')),
        status TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 1
    )''')


class DurableReceiptTrigger(ReceiptTriggerAdapter):
    """Claim once before I/O. Interrupted claims require operator reconciliation."""
    def create_receipt_for_request(self, request_id):
        # The outer P3 trigger validates finalisation and calls this after commit.
        with database.transaction() as conn:
            row = conn.execute('SELECT state FROM receipt_recovery WHERE request_id=?', (request_id,)).fetchone()
            if row and row['state'] != 'RETRY':
                raise ReceiptAttemptSkipped(row['state'])
            conn.execute('''INSERT INTO receipt_recovery(request_id,state,status)
                VALUES (?, 'IN_PROGRESS','IN_PROGRESS')
                ON CONFLICT(request_id) DO UPDATE SET state='IN_PROGRESS',status='IN_PROGRESS',attempts=attempts+1''', (request_id,))
        try:
            result = super().create_receipt_for_request(request_id)
            from decisions.finalisation_store import get_finalisation_record
            finalisation = get_finalisation_record(request_id)
            for field, key in (("requestHash","requestHash"), ("outcome","outcome"),
                               ("policyVersion","policyVersion"), ("reasonCode","reasonCode"),
                               ("createdAt","finalisedAt")):
                if result['receipt'][field] != finalisation[key]:
                    raise CardanoResponseError('Receipt finalisation binding mismatch')
            status = result['cardano']['status']
            # PENDING can be reconciled using the existing P4 idempotent service.
            # FAILED/UNAVAILABLE envelopes contain no explicit retryability flag.
            state = {'CONFIRMED':'COMPLETE','PENDING':'RETRY'}.get(status,'BLOCKED')
        except Exception as error:
            failure = classify_receipt_failure(error)
            self._finish(request_id, 'RETRY' if failure['retryable'] is True else 'BLOCKED', failure['status'])
            raise
        self._finish(request_id, state, status)
        return result

    @staticmethod
    def _finish(request_id, state, status):
        with database.transaction() as conn:
            conn.execute('UPDATE receipt_recovery SET state=?,status=? WHERE request_id=? AND state=\'IN_PROGRESS\'', (state,status,request_id))


class AuthoritativeReceiptRecoverySource:
    def get_pending_receipt_request_ids(self):
        with closing(database.get_connection()) as conn:
            return [row[0] for row in conn.execute('''SELECT f.request_id FROM finalisations f
                LEFT JOIN receipt_recovery r ON r.request_id=f.request_id
                WHERE f.is_final=1 AND (r.request_id IS NULL OR r.state='RETRY')
                ORDER BY f.finalised_at,f.request_id''')]
