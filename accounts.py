from flask import Blueprint, abort, g, redirect, render_template, request
from auth import browser_zone, hash_password, password_matches, password_error, signed_out_response, logout
from models import db, User, LoginSession, AccountToken

accounts = Blueprint("accounts", __name__)


@accounts.route("/you", methods=["GET", "POST"])
def you():
    if request.method == "GET":
        return render_template("you.html")
    action = request.form.get("action")
    if action == "logout":
        return logout()
    user = User.query.filter_by(id=g.uid, version=g.user["version"]).with_for_update().first_or_404()
    if action == "zone":
        user.zone = browser_zone(request.form)
        if user.zone != request.form.get("zone"):
            abort(400)
    elif action in ("password", "delete"):
        if not password_matches(user, request.form.get("current", "")):
            abort(400, "Check your current password.")
        if action == "delete":
            if request.form.get("confirm_delete") != "on":
                abort(400)
            db.session.delete(user)
            db.session.commit()
            return signed_out_response()
        password = request.form.get("password", "")
        if error := password_error(password):
            abort(400, error)
        if password != request.form.get("confirm"):
            abort(400, "Passwords do not match.")
        user.password_hash = hash_password(password)
        user.version += 1
        AccountToken.query.filter_by(user_id=g.uid).delete()
        LoginSession.query.filter(LoginSession.user_id == g.uid, LoginSession.id != g.login_id).delete()
    else:
        abort(400)
    db.session.commit()
    return redirect("/you", 303)
