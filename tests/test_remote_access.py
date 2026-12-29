"""Network isolation and input validation for the remote-access launcher."""
import importlib.util
from pathlib import Path
from unittest.mock import Mock
import pytest

spec = importlib.util.spec_from_file_location('remote_access', Path(__file__).resolve().parents[1]/'scripts/remote_access.py')
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)


def test_domain_requires_https_hostname():
    assert remote.normalize_domain('https://Example.ngrok-free.dev/') == 'example.ngrok-free.dev'
    for bad in ['http://example.com','https://user:pass@example.com','localhost','example.com/path','https://example.com:8080','example.com?token=x','example.com/#x']:
        with pytest.raises(ValueError): remote.normalize_domain(bad)


def test_isolated_agent_does_not_inherit_other_accounts(monkeypatch):
    monkeypatch.setenv('NGROK_AUTHTOKEN','unrelated-account-token')
    monkeypatch.setenv('NGROK_API_KEY','unrelated-account-key')
    monkeypatch.setenv('SAFEPLACE_TEST_VALUE','keep-this')
    env=remote.isolated_agent_environment()
    assert not any(key.upper().startswith('NGROK_') for key in env)
    assert env['SAFEPLACE_TEST_VALUE']=='keep-this'


def test_existing_other_project_domain_rejected_without_mutation(monkeypatch):
    monkeypatch.setattr(remote,'all_agent_apis',lambda:['http://127.0.0.1:4045'])
    api=Mock(return_value={'tunnels':[{'public_url':'https://occupied.ngrok-free.dev'}]})
    monkeypatch.setattr(remote,'request',api)
    with pytest.raises(RuntimeError,match='already used'):remote.ensure_unique_domain('occupied.ngrok-free.dev')
    assert all(call.kwargs.get('method','GET')=='GET' for call in api.call_args_list)


def test_stop_checks_target_before_deleting(monkeypatch):
    api=Mock(return_value={'tunnels':[{'name':remote.NAME,'config':{'addr':'http://127.0.0.1:8502'}}]})
    monkeypatch.setattr(remote,'request',api)
    monkeypatch.setattr(remote,'owned_agent',lambda *a:None)
    with pytest.raises(RuntimeError,match='different target'):remote.stop()
    assert api.call_count==1


def test_no_changes_if_inspection_process_is_not_ours(monkeypatch):
    monkeypatch.setattr(remote,'request',Mock(return_value={'tunnels':[]}))
    def reject():raise RuntimeError('not owned')
    monkeypatch.setattr(remote,'owned_agent',reject)
    with pytest.raises(RuntimeError,match='not owned'):remote.stop()
    assert remote.request.call_count==1


def test_stop_removes_only_named_safeplace_tunnel(monkeypatch,tmp_path):
    api=Mock(return_value={'tunnels':[{'name':remote.NAME,'public_url':'https://safe.example.com','config':{'addr':remote.TARGET}}]})
    monkeypatch.setattr(remote,'request',api)
    owner=Mock();monkeypatch.setattr(remote,'owned_agent',owner)
    monkeypatch.setattr(remote,'STATE',tmp_path/'state.json')
    remote.stop()
    assert api.call_args_list[-1].args==(remote.API+'/api/tunnels/'+remote.NAME,'DELETE')
    owner.assert_called_with('stop')
