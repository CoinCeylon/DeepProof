"""Run one recovery pass against the configured authoritative database."""
from app.integrated_database import initialize_integrated_database
from decisions.receipt_integration_adapter import create_authoritative_receipt_trigger
from decisions.durable_receipt_recovery import DurableReceiptTrigger, AuthoritativeReceiptRecoverySource
from decisions.receipt_recovery import recover_pending_receipts

if __name__ == '__main__':
    initialize_integrated_database()
    results = recover_pending_receipts(recovery_source=AuthoritativeReceiptRecoverySource(), receipt_service=DurableReceiptTrigger(create_authoritative_receipt_trigger()))
    for result in results:
        print(result['requestId'], result['status'], result.get('receiptResult', {}).get('cardano', {}).get('status', ''))
