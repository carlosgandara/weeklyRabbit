import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import jwt
from flask import abort, current_app


def enabled(key, *required):
    return os.getenv(key) == "1" and all(os.getenv(k) for k in required)


def mail_enabled():
    return enabled("ENABLE_EMAIL", "BREVO_API_KEY", "EMAIL_FROM", "PUBLIC_URL")


def google_enabled():
    return enabled("ENABLE_GOOGLE", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "PUBLIC_URL")


def send(email, purpose, raw):
    action = "Verify my email" if purpose == "verify" else "Reset my password"
    link = os.environ["PUBLIC_URL"].rstrip("/") + "/account/" + purpose + "#" + raw
    body = dict(sender={"email": os.environ["EMAIL_FROM"], "name":"Weekly Rabbit"},
                to=[{"email":email}], subject="Weekly Rabbit · "+action,
                htmlContent=f'<p><a style="background:#482c49;color:white;padding:12px" href="{link}">{action}</a></p>'
                            f'<p>Or open {link}</p><p>Expires in one hour. Request a new link if expired.</p>')
    try:
        req = Request("https://api.brevo.com/v3/smtp/email", json.dumps(body).encode(),
                      {"api-key":os.environ["BREVO_API_KEY"], "Content-Type":"application/json"})
        with urlopen(req, timeout=10):
            pass
    except OSError:
        current_app.logger.warning("Email delivery failed")
        abort(503, "Email delivery failed. Please retry.")


def google_settings():
    return dict(client_id=os.environ["GOOGLE_CLIENT_ID"],
                redirect_uri=os.environ["PUBLIC_URL"].rstrip("/") + "/google/callback")


def google_url(state, nonce):
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(dict(
        **google_settings(), scope="openid email", response_type="code", state=state, nonce=nonce))


def google_claims(code, nonce):
    fields = dict(**google_settings(), client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
                  code=code, grant_type="authorization_code")
    try:
        with urlopen("https://oauth2.googleapis.com/token", urlencode(fields).encode(), timeout=10) as res:
            token = json.load(res)["id_token"]
        keys = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=10)
        key = keys.get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=fields["client_id"],
                            issuer=["https://accounts.google.com","accounts.google.com"],
                            options={"require":["exp","sub","email","iat"]})
    except (OSError, ValueError, KeyError, jwt.PyJWTError):
        current_app.logger.warning("Google callback failed")
        abort(400, "Restart Google sign-in.")
    if claims.get("nonce") != nonce or claims.get("email_verified") is not True:
        abort(403)
    return claims
