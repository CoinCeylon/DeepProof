from unittest.mock import patch
import pytest
from request_management.app.services.corroboration_submission_boundary import prepare_corroboration_submission


def args():
    return dict(request_id='req_test',response='SUPPORTS_REQUEST',proof={'request_id':'req_test','response':'SUPPORTS_REQUEST','action':'CORROBORATE'},authenticated_user_id='u1',authenticated_device_id='d1')


def test_capture_once():
    with patch('request_management.app.services.corroboration_submission_boundary.create_submission_context') as capture:
        result=prepare_corroboration_submission(**args())
        capture.assert_called_once_with()
        assert result['submission_id']==capture.return_value.submission_id
        assert result['received_at']==capture.return_value.received_at
        assert result['authenticated_user_id']=='u1'

@pytest.mark.parametrize('field,value',[('request_id','other'),('response','RAISES_CONCERN'),('action','CONFIRM')])
def test_mismatch(field,value):
    data=args(); data['proof'][field]=value
    with patch('request_management.app.services.corroboration_submission_boundary.create_submission_context') as capture:
        with pytest.raises(ValueError):
            prepare_corroboration_submission(**data)
        capture.assert_not_called()
