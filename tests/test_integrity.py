from integrity import experiment, merkle_root


def test_signed_dataset_manifest_detects_active_changes():
    result=experiment()
    assert result['deletion_detected']
    assert result['replacement_detected']
    assert result['reordering_detected']
    assert result['forged_manifest_rejected']
    assert merkle_root([])==merkle_root([])
