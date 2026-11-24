from tests.hermes_cli.test_anon_auth_core import *
from tests.hermes_cli.test_anon_auth_core import _load_auth_store, _jwt, _shared_store
from hermes_cli import anon_auth
import pytest

@pytest.mark.parametrize('quarantined',[False,True])
def test_shared_guest_never_replaces_account(portal,tmp_path,quarantined):
    from hermes_cli.auth import _auth_store_lock,_load_auth_store,_save_auth_store
    from hermes_cli.auth_nous import _write_shared_nous_state
    guest=anon_auth.ensure_portal_identity(explicit=True)
    account={'access_token':_jwt(client_id='hermes-cli',account_tier='free'),'refresh_token':'synthetic-test-refresh','expires_at':'2030-01-01T00:00:00+00:00','auth_method':'oauth_device_code'}
    if quarantined:account['relogin_required']=True
    with _auth_store_lock():
        store=_load_auth_store();store.setdefault('providers',{})['nous']=account;_save_auth_store(store)
    _write_shared_nous_state(guest,renewal=False)
    result=anon_auth.ensure_portal_identity(explicit=True)
    assert result['refresh_token']=='synthetic-test-refresh'
    assert not anon_auth.is_guest_state(result)
    assert bool(result.get('relogin_required'))==quarantined
    assert _shared_store(tmp_path)['refresh_token']=='synthetic-test-refresh'
