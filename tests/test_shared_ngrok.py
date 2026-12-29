"""Verify switching order and rollback without touching a real ngrok account."""
import sys
from pathlib import Path
from unittest.mock import Mock
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import shared_ngrok as switcher


def fixture_state():
    return {'agent_api':'http://127.0.0.1:4045','public_url':'https://example.ngrok-free.dev',
            'previous':{'name':'command_line','proto':'http','addr':'http://127.0.0.1:8502','domain':'example.ngrok-free.dev','inspect':False},
            'safeplace':{'name':'safeplace-home','proto':'http','addr':switcher.TARGET,'domain':'example.ngrok-free.dev','inspect':False}}


def tunnel(value):
    return {'name':value['name'],'public_url':'https://'+value['domain'],
            'config':{'addr':value['addr'],'inspect':value['inspect']}}


def prepare(monkeypatch):
    state=fixture_state()
    monkeypatch.setattr(switcher,'initialize',lambda:state)
    monkeypatch.setattr(switcher,'probe',Mock())
    monkeypatch.setattr(switcher,'save',Mock())
    monkeypatch.setattr(switcher,'show',Mock())
    return state


def test_switch_stops_old_before_starting_new(monkeypatch):
    state=prepare(monkeypatch)
    monkeypatch.setattr(switcher,'active',lambda s:[tunnel(state['previous'])])
    api=Mock(return_value=tunnel(state['safeplace']));monkeypatch.setattr(switcher,'request',api)
    switcher.switch('safeplace')
    assert api.call_args_list[0].args==(state['agent_api']+'/api/tunnels/command_line','DELETE')
    assert api.call_args_list[1].args==(state['agent_api']+'/api/tunnels','POST',state['safeplace'])


def test_dead_destination_does_not_disconnect_old(monkeypatch):
    prepare(monkeypatch)
    monkeypatch.setattr(switcher,'probe',Mock(side_effect=OSError('offline')))
    api=Mock();monkeypatch.setattr(switcher,'request',api)
    with pytest.raises(OSError):switcher.switch('safeplace')
    api.assert_not_called()


def test_creation_failure_restores_previous_mapping(monkeypatch):
    state=prepare(monkeypatch)
    monkeypatch.setattr(switcher,'active',lambda s:[tunnel(state['previous'])])
    api=Mock(side_effect=[None,OSError('ngrok rejected new endpoint'),tunnel(state['previous'])])
    monkeypatch.setattr(switcher,'request',api)
    with pytest.raises(RuntimeError,match='did not complete'):switcher.switch('safeplace')
    assert api.call_args_list[-1].args==(state['agent_api']+'/api/tunnels','POST',state['previous'])


def test_already_selected_is_idempotent(monkeypatch):
    state=prepare(monkeypatch)
    monkeypatch.setattr(switcher,'active',lambda s:[tunnel(state['safeplace'])])
    api=Mock();monkeypatch.setattr(switcher,'request',api)
    switcher.switch('safeplace');api.assert_not_called()


def test_unexpected_target_not_modified(monkeypatch):
    state=prepare(monkeypatch);other=tunnel(state['previous']);other['config']['addr']='http://127.0.0.1:9999'
    monkeypatch.setattr(switcher,'active',lambda s:[other])
    api=Mock();monkeypatch.setattr(switcher,'request',api)
    with pytest.raises(RuntimeError,match='unexpected application'):switcher.switch('safeplace')
    api.assert_not_called()


def test_duplicate_domain_not_modified(monkeypatch):
    state=prepare(monkeypatch)
    monkeypatch.setattr(switcher,'active',lambda s:[tunnel(state['previous']),tunnel(state['safeplace'])])
    api=Mock();monkeypatch.setattr(switcher,'request',api)
    with pytest.raises(RuntimeError,match='Multiple endpoints'):switcher.switch('safeplace')
    api.assert_not_called()


def test_browser_launch_bypasses_cached_other_project():
    from urllib.parse import urlsplit, parse_qs
    base='https://example.ngrok-free.dev'
    first=switcher.fresh_browser_url(base,'previous')
    second=switcher.fresh_browser_url(base,'previous')
    assert first!=second
    assert urlsplit(first).hostname=='example.ngrok-free.dev'
    assert parse_qs(urlsplit(first).query)['project']==['bank-ai']
    assert parse_qs(urlsplit(switcher.fresh_browser_url(base,'safeplace')).query)['project']==['safeplace']


def test_retired_switcher_cannot_touch_bank_account(monkeypatch):
    api=Mock();monkeypatch.setattr(switcher,'request',api)
    with pytest.raises(RuntimeError,match='retired'):switcher.initialize()
    api.assert_not_called()
