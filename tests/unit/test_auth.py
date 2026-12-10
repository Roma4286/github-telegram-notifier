import hashlib
import hmac

import jwt

from github_telegram_notifier.config import settings
from github_telegram_notifier.web.api.auth import (
    create_access_token,
    decode_access_token,
)
from github_telegram_notifier.web.webhook_service.router import verify_signature


class TestAccessToken:
    def test_round_trip(self):
        assert decode_access_token(create_access_token(42)) == 42

    def test_expired_token_is_rejected(self, monkeypatch):
        monkeypatch.setattr(settings, "access_token_expire_minutes", -1)
        assert decode_access_token(create_access_token(42)) is None

    def test_token_signed_with_another_key_is_rejected(self):
        forged = jwt.encode(
            {"sub": "42"}, "another-key-" * 4, algorithm=settings.jwt_algorithm
        )
        assert decode_access_token(forged) is None

    def test_token_without_a_user_is_rejected(self):
        token = jwt.encode(
            {"foo": "bar"}, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
        )
        assert decode_access_token(token) is None

    def test_token_without_an_expiry_is_rejected(self):
        token = jwt.encode(
            {"sub": "42"}, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
        )
        assert decode_access_token(token) is None

    def test_garbage_is_rejected(self):
        assert decode_access_token("not-a-token") is None


class TestWebhookSignature:
    BODY = b'{"zen": "Keep it logically awesome."}'

    def sign(self, body: bytes, secret: str | None = None) -> str:
        key = (secret or settings.github_webhook_secret).encode()
        return "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()

    def test_valid_signature(self):
        assert verify_signature(self.BODY, self.sign(self.BODY))

    def test_signature_of_another_body(self):
        assert not verify_signature(self.BODY + b" ", self.sign(self.BODY))

    def test_signature_with_another_secret(self):
        assert not verify_signature(self.BODY, self.sign(self.BODY, "wrong"))

    def test_missing_or_malformed_signature(self):
        assert not verify_signature(self.BODY, None)
        assert not verify_signature(self.BODY, "")
        assert not verify_signature(self.BODY, self.sign(self.BODY)[7:])
