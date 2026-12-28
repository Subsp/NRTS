"""Optional OIDC (OpenID Connect，开放身份连接协议) resource-server adapter.

Pass an operator-pinned public signing key set, the exact issuer, audience, client and
an explicit mapping from provider subjects to existing local non-administrator accounts.
No discovery, network access, browser client, password or client secret is needed.
Use a dedicated login scope. Only a trusted server-side caller should invoke login_oidc.
Replace the provider with fresh trusted configuration on rotation or binding changes.
The old provider's sessions become invalid. Upstream logout is not an introspection event.
"""
from __future__ import annotations

import hashlib
import json
from urllib.parse import urlsplit

from .access import _name


class OIDCProvider:
    def __init__(self, *, issuer: str, audience: str, client_id: str, jwks: dict,
                 subject_users: dict[str, str], required_scope: str = "nrts:login"):
        try:
            import jwt
            from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
        except ImportError:
            raise ValueError("外部身份功能需要 PyJWT 和 cryptography") from None
        self._jwt = jwt
        for value in (issuer, audience, client_id, required_scope):
            if not isinstance(value, str) or not value or len(value) > 2048 or any(c.isspace() for c in value):
                raise ValueError("外部身份配置无效")
        try:
            uri = urlsplit(issuer)
            if (uri.scheme != "https" or not uri.hostname or uri.username is not None
                    or uri.password is not None or uri.query or uri.fragment):
                raise ValueError
            _ = uri.port
        except ValueError:
            raise ValueError("签发方必须使用可信的加密地址") from None
        if not isinstance(subject_users, dict) or not subject_users:
            raise ValueError("需要配置外部主体与本机账号的对应关系")
        self._bindings = {}
        bound = set()
        for subject, user in subject_users.items():
            if (not isinstance(subject, str) or not subject.strip() or len(subject) > 255
                    or subject == "*" or subject != subject.strip()):
                raise ValueError("外部主体标识无效")
            uid, name = _name(user)
            if uid in bound:
                raise ValueError("每个本机账号只能绑定一个外部主体")
            bound.add(uid)
            self._bindings[subject] = name

        self._keys = {}
        fingerprints = []
        if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
            raise ValueError("需要可信签发方的公开密钥集合")
        for key in jwks["keys"]:
            if not isinstance(key, dict) or any(part in key for part in ("k", "p", "q", "d", "dp", "dq", "qi", "oth")):
                raise ValueError("仅可配置公开验签密钥")
            if key.get("kty") != "RSA" or key.get("use", "sig") != "sig" or key.get("alg", "RS256") != "RS256":
                continue
            if "key_ops" in key and key["key_ops"] != ["verify"]:
                continue
            kid = key.get("kid")
            if not isinstance(kid, str) or not kid.strip() or len(kid) > 512 or kid in self._keys:
                raise ValueError("验签密钥标识缺失或重复")
            try:
                public = {k: key[k] for k in ("kty", "n", "e")}
                parsed = jwt.PyJWK.from_dict(public, algorithm="RS256").key
                if not isinstance(parsed, RSAPublicKey) or parsed.key_size < 2048:
                    raise ValueError
                self._keys[kid] = parsed
                fingerprints.append((kid, public["n"], public["e"]))
            except (ValueError, TypeError, KeyError, OverflowError, jwt.PyJWTError):
                raise ValueError("签发方公开验签密钥无效") from None
        if not self._keys:
            raise ValueError("没有受支持的公开验签密钥")
        self._issuer = issuer
        self._audience = audience
        self._client_id = client_id
        self._scope = required_scope
        config = (issuer, audience, client_id, required_scope, self._bindings, sorted(fingerprints))
        self.stamp = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()

    def verify(self, token: str) -> tuple[str, int]:
        """Validate the access token, return only the bound local name and fixed expiry."""
        jwt = self._jwt
        try:
            if not isinstance(token, str) or not token.isascii() or not 1 <= len(token) <= 32768:
                raise ValueError
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or any(k in header for k in ("crit", "jku", "x5u", "jwk")):
                raise ValueError
            claims = jwt.decode(
                token, self._keys[header["kid"]], algorithms=["RS256"],
                issuer=self._issuer, audience=self._audience,
                options={"require": ["iat", "iss", "aud", "sub", "exp", "scope"]},
            )
            if type(claims["iat"]) is not int or type(claims["exp"]) is not int or claims["exp"] <= claims["iat"]:
                raise ValueError
            # Keycloak bearer access tokens or explicit access-token media type.
            if claims.get("typ") != "Bearer" and header.get("typ") not in ("at+jwt", "application/at+jwt"):
                raise ValueError
            if claims.get("typ") not in (None, "Bearer"):
                raise ValueError
            clients = [claims[k] for k in ("azp", "client_id") if k in claims]
            if not clients or not all(v == self._client_id for v in clients):
                raise ValueError
            if not isinstance(claims["scope"], str) or self._scope not in claims["scope"].split():
                raise ValueError
            return self._bindings[claims["sub"]], claims["exp"]
        except (KeyError, ValueError, TypeError, OverflowError, RecursionError, jwt.PyJWTError):
            raise PermissionError("外部身份凭据无效或未获授权") from None

