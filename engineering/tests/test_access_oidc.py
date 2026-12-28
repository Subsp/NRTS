"""Optional local provider checks, using a signing key created only in this process."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
import json
import secrets
import time

from nrts.engineering import access
from nrts.engineering.access import Access
from nrts.engineering.access_oidc import OIDCProvider

try:
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
except ImportError:
    jwt = None


@skipUnless(jwt is not None, "Optional provider requires PyJWT and cryptography")
class ProviderTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.signer.public_key()))
        cls.jwk = dict(public, kid="test-key", use="sig", alg="RS256")

    def setUp(self):
        self.config = dict(issuer="https://login.example.invalid/realms/test", audience="nrts-resource",
                           client_id="workbench", subject_users={"scope-1": "张", "scope-2": "管理员"},
                           jwks={"keys": [self.jwk]})
        self.provider = OIDCProvider(**self.config)
        self.now = int(time.time())
        self.claims = dict(iss=self.config["issuer"], aud=self.config["audience"], typ="Bearer",
                           sub="scope-1", scope="profile nrts:login", azp=self.config["client_id"],
                           iat=self.now - 2, exp=self.now + 55, roles=["admin"], preferred_username="管理员")

    def sign(self, fields=None, *, kid="test-key", header_type="JWT"):
        return jwt.encode(fields or self.claims, self.signer, algorithm="RS256",
                          headers={"kid": kid, "typ": header_type})

    def test_pinned_signature_claims_and_scope(self):
        self.assertEqual(self.provider.verify(self.sign()), ("张", self.now + 55))
        standard = dict(self.claims)
        del standard["typ"]
        standard["client_id"] = standard.pop("azp")
        self.assertEqual(self.provider.verify(self.sign(standard, header_type="at+jwt"))[0], "张")
        invalid = [
            dict(aud="other"), dict(iss="https://wrong.example.invalid"), dict(exp=self.now - 1),
            dict(iat=self.now + 600), dict(nbf=self.now + 600), dict(azp="unrelated-client"),
            dict(client_id="other"), dict(typ="ID"), dict(sub="not-bound"),
            dict(scope="nrts:login:another"), dict(scope=[]),
        ]
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(PermissionError):
                self.provider.verify(self.sign(dict(self.claims, **change)))
        for value in ("", None, "unknown", self.sign(kid="retired"), self.sign(standard)):
            with self.assertRaises(PermissionError):
                self.provider.verify(value)
        for change in (
            dict(jwks={"keys": []}), dict(jwks={"keys": [self.jwk, self.jwk]}),
            dict(subject_users={"unbound": "同名", "other": "同名"}),
            dict(issuer="http://id.example.invalid/"),
        ):
            with self.assertRaises(ValueError):
                OIDCProvider(**dict(self.config, **change))

    def test_bound_account_no_external_admin_session_expiry_and_revoke(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            identity = Access(root, oidc=self.provider)
            pw = secrets.token_urlsafe(25)
            identity.setup("管理员", pw)
            admin = identity.lookup(identity.login("管理员", pw))
            token = self.sign()
            with self.assertRaises(PermissionError):
                identity.login_oidc(token)
            identity.set_user(admin, "张", "engineer", ["bench"], ["A"], secrets.token_urlsafe(25))
            with self.assertRaises(PermissionError):
                identity.login_oidc(self.sign(dict(self.claims, sub="scope-2")))
            session = identity.login_oidc(token)
            actor = identity.lookup(session)
            self.assertEqual(actor["role"], "engineer")
            self.assertTrue(identity.allowed(actor, "edit", "bench", ["A::one"]))
            self.assertFalse(identity.allowed(actor, "manage"))
            self.assertFalse(identity.allowed(actor, "edit", "bench", ["B"]))
            for secret in (session, token, pw):
                self.assertNotIn(secret.encode(), identity.path.read_bytes())
            unlinked = OIDCProvider(**dict(self.config, subject_users={"another": "张"}))
            self.assertFalse(Access(root, oidc=unlinked).allowed(actor, "read", "bench"))
            self.assertFalse(Access(root).allowed(actor, "read", "bench"))
            with patch.object(access, "_now", return_value=self.claims["exp"]):
                self.assertIsNone(identity.lookup(session))
            session = identity.login_oidc(token)
            identity.set_user(admin, "张", "reader", ["bench"], [], enabled=False)
            self.assertIsNone(identity.lookup(session))
            with self.assertRaises(PermissionError):
                identity.login_oidc(token)

