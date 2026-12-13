import hashlib
import os
import re
import secrets
import time
from contextlib import closing
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import bcrypt
from flask import (Blueprint, abort, current_app, g, redirect, render_template,
                   request, session)
from storage import connect, lock, Postgres
import providers

accounts = Blueprint("accounts", __name__)
POLICY = "2026-12-13"
PUBLIC = {"static", "accounts.access", "accounts.google", "accounts.callback",
          "accounts.policy", "health"}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash():
    password = request.form.get("password", "")
    if password != request.form.get("confirm"):
        abort(400, "The passwords differ. Enter them again.")
    if len(password) < 10 or len(password.encode()) > 72:
        abort(400, "Use at least 10 characters and at most 72 bytes.")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def matches(password, user):
    return bool(user and len(password.encode()) <= 72 and
                bcrypt.checkpw(password.encode(), user["password"].encode()))


def signed_in(user):
    session.clear()
    session.update(token=secrets.token_hex(24),uid=user["id"], version=user["version"])
    session.permanent = True
    return redirect("/", 303)


@accounts.before_app_request
def protect():
    if request.endpoint in ("static","static_schedule","health"):
        return
    token = session.setdefault("token", secrets.token_hex(24))
    if request.method == "POST" and request.form.get("token") != token:
        abort(403)
    if request.endpoint in PUBLIC:
        return
    with closing(connect()) as db, db:
        g.user = db.execute("SELECT * FROM users WHERE id=? AND version=?",
                            (session.get("uid"), session.get("version"))).fetchone()
    if not g.user:
        session.clear()
        return redirect("/account/login", 303)
    g.uid = g.user["id"]
    if g.user["policy"] != POLICY and request.endpoint != "accounts.you":
        return redirect("/you", 303)


@accounts.after_app_request
def headers(response):
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def throttle(key):
    now = int(time.time())
    with closing(connect()) as db, db:
        db.execute("DELETE FROM attempts WHERE expires<?", (now,))
        db.execute("DELETE FROM tickets WHERE expires<?", (now,))
        for value, limit in [(key, 12), (request.remote_addr or "", 80)]:
            n = db.execute("""INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(bucket)
                           DO UPDATE SET hits=attempts.hits+1 RETURNING hits""",
                           (digest(value), now + 600)).fetchone()[0]
            if n > limit:
                abort(429)


def require_consent():
    if not all(request.form.get(k) == "on" for k in ("adult", "terms")):
        abort(400, "Confirm your age and accept both policies.")


def zone():
    name = request.form.get("zone", "UTC")
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        abort(400)
    return name


@accounts.route("/policy/<kind>")
def policy(kind):
    if kind not in ("terms", "privacy"):
        abort(404)
    return render_template("account.html", mode=kind)


def form(mode, message=""):
    return render_template("account.html", mode=mode, message=message,
                           mail=providers.mail_enabled(), google=providers.google_enabled())


@accounts.route("/account/<mode>", methods=["GET", "POST"])
def access(mode):
    if mode not in ("login", "register", "forgot", "verify", "reset", "setup"):
        abort(404)
    if request.method == "GET":
        return form(mode)
    email = request.form.get("email", "").strip().lower()
    throttle(email or "form-" + session["token"])
    if mode in ("login", "register", "forgot"):
        if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            abort(400, "Enter a valid email address.")
        with closing(connect()) as db, db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if mode == "login":
                if not matches(request.form.get("password", ""), user):
                    return form(mode, "Check your email and password.")
                return signed_in(user)
            if not providers.mail_enabled():
                abort(503, "Email delivery is unavailable.")
            purpose = "verify" if mode == "register" else "reset"
            allowed = (user is None) == (purpose == "verify")
            if allowed:
                raw = secrets.token_urlsafe(32)
                db.execute("INSERT INTO tickets VALUES(?,?,?,?,?)",
                           (digest(raw), email, purpose, int(time.time())+3600,
                            user["version"] if user else 0))
        if allowed:
            providers.send(email, purpose, raw)
        return form("sent", "If eligible, check your email. The link expires in one hour.")
    now = int(time.time())
    with closing(connect()) as db, db:
        google_id = None
        if mode == "setup":
            identity = session.get("identity", {})
            if identity.get("expires", 0) < now:
                abort(400, "Start Google sign-in again.")
            email, google_id = identity["email"], identity["sub"]
        else:
            ticket = db.execute("DELETE FROM tickets WHERE digest=? AND purpose=? AND expires>? RETURNING *",
                                (digest(request.form.get("code", "")), mode, now)).fetchone()
            if not ticket:
                abort(400, "This link expired or was used. Request a new link.")
            email = ticket["email"]
        password = password_hash()
        if mode == "reset":
            user = db.execute("""UPDATE users SET password=?, version=version+1
                              WHERE email=? AND version=? RETURNING *""",
                              (password, email, ticket["version"])).fetchone()
            if not user:
                abort(400)
        else:
            require_consent()
            user = db.execute("""INSERT INTO users(email,password,google_id,accepted,policy,zone)
                              VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING *""",
                              (email, password, google_id, now, POLICY, zone())).fetchone()
            if not user:
                abort(409, "An account already exists. Sign in with your password.")
        db.execute("DELETE FROM tickets WHERE email=?", (email,))
    return signed_in(user)


@accounts.get("/google")
def google():
    if not providers.google_enabled():
        abort(404)
    session["state"] = secrets.token_urlsafe(32)
    session["nonce"] = secrets.token_urlsafe(32)
    return redirect(providers.google_url(session["state"], session["nonce"]))


@accounts.get("/google/callback")
def callback():
    state = session.pop("state", None)
    if not state or state != request.args.get("state") or not providers.google_enabled():
        abort(400)
    identity = providers.google_claims(request.args.get("code", ""), session.pop("nonce"))
    email = identity["email"].lower()
    with closing(connect()) as db, db:
        user = db.execute("SELECT * FROM users WHERE google_id=?", (identity["sub"],)).fetchone()
        if user:
            return signed_in(user)
        if db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
            return form("login", "This email already has an account. Sign in with your password.")
    session["identity"] = dict(email=email, sub=identity["sub"], expires=int(time.time())+600)
    return redirect("/account/setup", 303)


@accounts.route("/you", methods=["GET","POST"])
def you():
    if request.method == "GET":
        return render_template("you.html", consent=g.user["policy"] != POLICY)
    action = request.form.get("action")
    if action == "logout":
        session.clear()
        return redirect("/account/login", 303)
    with closing(connect()) as db, db:
        lock(db)
        if action == "consent":
            require_consent()
            db.execute("UPDATE users SET accepted=?,policy=? WHERE id=?", (int(time.time()), POLICY, g.uid))
        elif action == "zone":
            db.execute("UPDATE users SET zone=? WHERE id=?", (zone(), g.uid))
        elif action in ("password", "delete"):
            if not matches(request.form.get("current",""), g.user):
                abort(400, "Check your current password.")
            db.execute("DELETE FROM tickets WHERE email=?", (g.user["email"],))
            if action == "delete":
                if request.form.get("confirm_delete") != "on":
                    abort(400)
                db.execute("DELETE FROM users WHERE id=?", (g.uid,))
                session.clear()
                return redirect("/account/login", 303)
            user = db.execute("UPDATE users SET password=?,version=version+1 WHERE id=? RETURNING *",
                              (password_hash(),g.uid)).fetchone()
            return signed_in(user)
        else:
            abort(400)
    return redirect("/you", 303)
