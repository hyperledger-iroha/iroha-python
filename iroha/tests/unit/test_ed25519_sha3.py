"""Compare constant-time signing with the reference calculation in Python"""

import hashlib

import pytest

from iroha import Iroha, IrohaCrypto, ed25519_sha3


def _bytes(label, length=32):
    """Derive fixed test input so that a failure can be repeated"""
    return hashlib.sha3_512(label.encode()).digest()[:length]


@pytest.mark.parametrize('case', range(40))
def test_matches_reference(case):
    """Existing accounts keep their public keys and signatures"""
    secret = _bytes('secret {}'.format(case))
    message = _bytes('message {}'.format(case)) * (case % 5)

    public = ed25519_sha3.publickey(secret)
    assert public == ed25519_sha3.publickey_unsafe(secret)

    signature = ed25519_sha3.signature(message, secret, public)
    assert signature == ed25519_sha3.signature_unsafe(message, secret, public)
    ed25519_sha3.checkvalid(signature, message, public)


def test_rejects_altered_message():
    secret = _bytes('secret')
    public = ed25519_sha3.publickey(secret)
    signature = ed25519_sha3.signature(b'message', secret, public)
    with pytest.raises(ed25519_sha3.SignatureMismatch):
        ed25519_sha3.checkvalid(signature, b'another message', public)


def test_private_keys_avoid_reference_code(monkeypatch):
    """Deriving a key and signing must not fall back to the unsafe functions"""
    def fail(*_args):
        raise AssertionError('A private key reached a function that is not constant time')

    for name in ('publickey_unsafe', 'signature_unsafe', 'scalarmult', 'scalarmult_B', 'encodeint'):
        monkeypatch.setattr(ed25519_sha3, name, fail)

    private_key = IrohaCrypto.private_key()
    transaction = Iroha('admin@test').transaction([])
    query = Iroha('admin@test').query('GetAccount', account_id='admin@test')
    IrohaCrypto.sign_transaction(transaction, private_key)
    IrohaCrypto.sign_query(query, private_key)
    monkeypatch.undo()

    assert IrohaCrypto.is_signature_valid(transaction, transaction.signatures[0])
    assert IrohaCrypto.is_signature_valid(query, query.signature)
