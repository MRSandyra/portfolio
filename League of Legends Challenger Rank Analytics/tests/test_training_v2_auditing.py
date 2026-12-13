from io import BytesIO
import json
import os
import uuid

import pytest

from lol_analytics.training_v2.auditing import PathAudit
from lol_analytics.training_v2.governance import PROJECT_ROOT
from lol_analytics.training_v2.preflight import probe_metadata, run_preflight


@pytest.mark.parametrize("relative", ["data/raw/blocked.parquet", "data/raw/../raw/blocked.csv", "data/raw/events_europe_future_500.parquet"])
def test_audit_classifier_rejects_raw_before_io(relative):
    guard=PathAudit()
    with pytest.raises(PermissionError,match="raw v1 access"):
        guard.check_read(PROJECT_ROOT / relative)
    assert guard.violation_count==1


def test_audit_classifier_allows_metadata_fixture_and_file_objects():
    guard=PathAudit()
    for value in (PROJECT_ROOT/'data/sample/events.jsonl',PROJECT_ROOT/'data/manifests/cohort-policy-v1.json',PROJECT_ROOT/'data/raw-sibling/fixture.json',BytesIO(b'fixture'),None,7):
        guard.check_read(value)
    assert guard.violation_count==0


@pytest.mark.parametrize("relative",["data/contracts/model-input-v1.json","src/lol_analytics/features.py","artifacts/final-models-2000/final_model_10m.joblib"])
def test_audit_classifier_protects_frozen_writes_without_touching_files(relative):
    guard=PathAudit()
    with pytest.raises(PermissionError,match="protected v1 mutation"):
        guard.check_write(PROJECT_ROOT/relative)


def test_audit_classifier_handles_arrow_source_lists():
    guard=PathAudit()
    with pytest.raises(PermissionError):
        guard.check_read([PROJECT_ROOT/'data/sample/events.jsonl',PROJECT_ROOT/'data/raw/blocked.parquet'])


def test_metadata_probe_is_revision_pinned_and_requests_no_events():
    revision='a'*40
    def opener(url,timeout):
        assert url=='https://huggingface.co/api/datasets/fixture/metadata/revision/'+revision
        return BytesIO(json.dumps({'sha':revision}).encode())
    result=probe_metadata('fixture/metadata',revision,opener=opener)
    assert result['status']=='passed' and not result['event_data_requested']


def test_metadata_probe_records_permission_failure_without_retrying_event_access():
    def opener(url,timeout):
        raise PermissionError(10013,'socket access denied')
    result=probe_metadata('fixture/metadata','a'*40,opener=opener)
    assert result['status']=='blocked' and not result['event_data_requested']


def test_successful_network_probe_does_not_authorize_real_profile():
    output=PROJECT_ROOT/'artifacts/training-v2'/('preflight-fixture-'+uuid.uuid4().hex)
    def opener(url,timeout):
        return BytesIO(json.dumps({'sha':url.rsplit('/',1)[1]}).encode())
    result=run_preflight(output,opener=opener)
    assert result['metadata_network_probe']['status']=='passed'
    assert result['status']=='blocked' and not result['profiling_performed']
    assert result['enrolled_real_cohorts']==result['actual_real_matches_processed']==0
    assert not result['source_event_open_attempted'] and not result['actual_real_training_performed']


def test_audit_classifier_resolves_alias_before_raw_access(monkeypatch):
    from lol_analytics.training_v2 import auditing
    guard = PathAudit()
    alias = str(PROJECT_ROOT / 'artifacts/training-v2/generated-alias.parquet')
    target = str(PROJECT_ROOT / 'data/raw/never-opened.parquet')
    original = auditing.os.path.realpath
    monkeypatch.setattr(auditing.os.path, 'realpath', lambda value, *args, **kwargs: target if str(value) == alias else original(value, *args, **kwargs))
    with pytest.raises(PermissionError, match='raw v1 access'):
        guard.check_read(alias)
