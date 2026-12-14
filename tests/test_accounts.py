from contextlib import closing
from pathlib import Path
import tempfile
import secrets
import unittest
from unittest.mock import patch
from datetime import date, timedelta
import app
import storage


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        config = patch.dict(app.app.config, TESTING=True, MAIL_ENABLED=True, NEON_AUTH_LINKING=True, NEON_AUTH_BASE_URL="https://auth.example.invalid", DATABASE=Path(self.temp.name)/"isolated.db")
        config.start()
        self.addCleanup(config.stop)
        with app.app.app_context():
            storage.setup()
        self.client = app.app.test_client()
        from datetime import datetime, UTC
        self.today = datetime.now(UTC).date().isoformat()

    def post(self, path, **fields):
        with self.client.session_transaction() as session:
            fields["token"] = session["csrf_token"]
        if fields.get("action") == "log":
            fields.setdefault("entry_id",secrets.token_hex(16))
        return self.client.post(path,data=fields)

    def register(self, email="test@example.invalid"):
        self.client.get("/register")
        data=dict(email=email,password="Example123!",terms_version="1.0",privacy_version="1.0",age_confirmed="1")
        self.assertEqual(self.post("/register",**data).status_code,400)
        with patch("auth.send_email") as send:
            self.assertEqual(self.post("/register",policy_agreed="1",**data).status_code,200)
            path="/verify-email?token="+send.call_args.args[-1]
        self.assertEqual(self.post(path).status_code,200)
        self.assertEqual(self.post(path).status_code,400)
        self.assertEqual(self.post("/login",email=email,password="Example123!").status_code,303)
        self.client.get("/")

    def test_sign_in_mascot(self):
        for path in ("/login", "/account/login"):
            page = self.client.get(path).data
            self.assertIn(b"/static/weekly-team.png", page)
            self.assertIn(b"Slow is fast.", page)
            self.assertNotIn(b"Weekly goals,", page)
            self.assertNotIn(b"one step at a time", page)
            self.assertNotIn(b"A rabbit riding", page)
            self.assertIn(b"Continue with Google", page)
            self.assertIn(b'name="password"', page)
        for path in ("/register", "/forgot-password", "/reset-password", "/verify-email"):
            self.assertNotIn(b"weekly-team.png", self.client.get(path).data)
        with self.client.get("/static/weekly-team.png") as image:
            self.assertEqual(image.mimetype, "image/png")

    def test_ownership(self):
        self.assertEqual(self.client.get("/").status_code,303)
        self.register()
        self.post("/week",action="create",unit="pages",target=5,name="Private")
        entry_id = secrets.token_hex(16)
        for _ in range(2):
            self.assertEqual(self.post("/",action="log",id=1,day=self.today,amount=2,
                                       entry_id=entry_id).status_code,303)
        self.assertIn(b"2 of 5 pages",self.client.get("/").data)
        self.assertIn(b"Private",self.client.get("/journal").data)
        self.post("/logout")
        self.register("other@example.invalid")
        for path in ("/","/week","/journal","/accomplishments","/you"):
            page = self.client.get(path)
            self.assertEqual(page.status_code,200)
            self.assertNotIn(b"Private",page.data)
        self.assertEqual(self.post("/",action="log",id=1,day=self.today,amount=2).status_code,400)
        self.assertEqual(self.post("/week",action="archive",id=1).status_code,404)
        self.post("/journal",action="undo",id=1)
        self.post("/logout")
        self.client.get("/account/login")
        self.post("/account/login",email="test@example.invalid",password="Example123!")
        self.assertIn(b"2 pages",self.client.get("/journal").data)

    def test_edit_restore(self):
        self.register()
        self.post("/week",action="create",name="Walk",unit="visits",target=3,repeat="on")
        self.post("/week",action="edit",id=1,name="Gym",target=5,color="#abcffa",repeat="on")
        self.assertIn(b"0 of 5 visits",self.client.get("/").data)
        self.post("/week",action="archive",id=1)
        self.assertNotIn(b"Gym",self.client.get("/").data)
        self.post("/week",action="restore",id=1)
        self.assertIn(b"Gym",self.client.get("/").data)
        self.assertEqual(self.post("/profile/delete",current_password="Example123!").status_code,400)
        self.assertEqual(self.post("/profile/delete",current_password="Example123!",confirm_delete="1").status_code,303)
        self.assertEqual(self.client.get("/").status_code,303)


    def test_backup_preview_and_csv(self):
        import io
        self.register()
        self.post("/week",action="create",name="Read",unit="pages",target=3)
        self.post("/",action="log",id=1,day=self.today,amount=2)
        data=self.client.get("/backup").data
        self.assertTrue(data.startswith(b"SQLite format"))
        self.assertNotIn(b"example.invalid",data)
        def upload(action, **fields):
            return self.post("/import", action=action, snapshot=(io.BytesIO(data),"test.sqlite"), **fields)
        self.assertIn(b"Confirm and Replace", self.client.get("/import").data)
        preview = upload("preview").json
        self.assertEqual(preview["dates"], [self.today])
        args = dict(preview_token=preview["preview_token"])
        self.assertEqual(upload("import", **args).status_code,409)
        response = self.post("/import/backup", **args)
        args.update(backup_token=response.headers["X-Import-Backup"],replace_confirmed="1")
        self.post("/",action="log",id=1,day=self.today,amount=1)
        self.assertEqual(upload("import", **args).status_code,409)
        self.post("/week", action="create", unit="visits", target=2, name="Keep")
        args = dict(preview_token=upload("preview").json["preview_token"])
        response = self.post("/import/backup", **args)
        args.update(backup_token=response.headers["X-Import-Backup"])
        self.assertEqual(upload("import", **args).status_code,409)
        self.assertEqual(upload("import", replace_confirmed="1", **args).status_code,200)
        self.assertIn(b"Keep", self.client.get("/week").data)
        self.assertIn(b"report-chart", self.client.get("/report").data)
        self.assertIn(b"2 pages",self.client.get("/journal").data)
        self.assertIn(b"Read,pages,2",self.client.get("/report?csv=1").data)
        self.post("/logout")
        self.register("other@example.invalid")
        self.assertEqual(upload("preview").status_code,400)
        self.assertNotIn(b"Read,pages",self.client.get("/report?csv=1").data)

    def test_import_cannot_attach_logs_to_a_closed_goal_version(self):
        import io
        self.register()
        with patch("app.local_today",return_value=date(2026,12,6)):
            self.post("/week",action="create",unit="pages",target=10,name="Read",repeat="on")
        with patch("app.local_today",return_value=date(2026,12,13)):
            self.post("/",action="log",id=1,day="2026-12-07",amount=2)
            saved=self.client.get("/backup").data
            self.post("/week",action="edit",id=1,name="Read",target=12,color="",repeat="on")
            for action in ("preview","import"):
                result=self.post("/import",action=action,snapshot=(io.BytesIO(saved),"saved.sqlite"))
                self.assertEqual(result.status_code,409)
                self.assertIn("goal changed",result.json["error"])
                self.assertIn(b"2 of 12 pages",self.client.get("/").data)

    def test_matching_dates_only(self):
        import io
        self.register()
        with patch("app.local_today",return_value=date(2026,12,13)):
            self.post("/week",action="create",unit="pages",target=10,name="Read")
            self.post("/",action="log",id=1,day="2026-12-07",amount=2)
            saved=self.client.get("/backup").data
            self.post("/",action="log",id=1,day="2026-12-07",amount=1)
            self.post("/",action="log",id=1,day="2026-12-08",amount=5)
            def upload(**fields):
                return self.post("/import",snapshot=(io.BytesIO(saved),"backup.sqlite"),**fields)
            preview=upload().json
            self.assertEqual(preview["dates"],["2026-12-07"])
            token=preview["preview_token"]
            backup=self.post("/import/backup",preview_token=token)
            result=upload(action="import",preview_token=token,replace_confirmed="1",
                          backup_token=backup.headers["X-Import-Backup"])
            self.assertEqual(result.status_code,200)
            csv=self.client.get("/report?format=csv&period=custom&start=2026-12-07&end=2026-12-08").data
            self.assertIn(b"Read,pages,2.0,2026-12-07",csv)
            self.assertIn(b"Read,pages,5.0,2026-12-08",csv)
            self.assertNotIn(b"Read,pages,1.0",csv)

    def test_profile_and_password(self):
        self.register()
        page=self.client.get("/you").data
        self.assertNotIn(b'Time zone',page)
        self.assertNotIn(b'name="zone"',page)
        self.assertEqual(self.post("/you",action="zone",zone="UTC").status_code,405)
        for link in ("/profile/password","/profile/delete","/report","/backup","/import","/logout"):
            self.assertIn(link.encode(),page)
        other=app.app.test_client()
        other.get("/login")
        with other.session_transaction() as session:
            token=session["csrf_token"]
        other.post("/login",data=dict(email="test@example.invalid",password="Example123!",csrf_token=token))
        self.assertEqual(other.get("/you").status_code,200)
        form=dict(current_password="wrong",new_password="NewPassword1!",confirm_password="NewPassword1!")
        self.assertEqual(self.post("/profile/password",**form).status_code,400)
        form["current_password"]="Example123!"
        self.assertEqual(self.post("/profile/password",**form).status_code,303)
        self.assertEqual(other.get("/you").status_code,303)
        self.assertIn(b"Password changed",self.client.get("/you").data)

    def test_browser_week_boundary(self):
        from datetime import datetime, UTC
        self.register()
        instant=datetime(2026,12,14,2,tzinfo=UTC)
        with patch("app.datetime") as clock:
            clock.now.side_effect=lambda zone: instant.astimezone(zone)
            self.assertIn(b"America/Los_Angeles",self.client.get("/journal?tz=America/Los_Angeles").data)
            self.assertIn(b"Mon, Dec 07",self.client.get("/journal").data)
            self.assertIn(b"Mon, Dec 14",self.client.get("/journal?tz=Asia/Tokyo").data)
            self.assertIn(b"Mon, Dec 07",self.client.get("/journal?offset=480").data)

    def test_google_identity(self):
        self.register()
        self.post("/logout")
        self.client.get("/neon-account/signup")
        with self.client.session_transaction() as session:
            headers={"X-CSRF-Token":session["csrf_token"]}
        with patch("auth.verified_neon_identity") as identity:
            def call(mode):
                return self.client.post("/neon-account/"+mode,headers=headers,json=dict(
                    token="mock",policy_agreed="1",terms_version="1.0",privacy_version="1.0",
                    age_confirmed="1",password="Example123!"))
            identity.return_value=("issuer","123","test@example.invalid")
            self.assertEqual(call("signup").status_code,409)
            self.assertEqual(call("signin").status_code,403)
            identity.return_value=("issuer","124","other@example.invalid")
            self.assertEqual(call("signin").json["code"],"google_signup_available")
            self.assertEqual(call("signup").status_code,200)
            self.assertIn(b"other@example.invalid",self.client.get("/you").data)
            self.post("/logout")
            self.client.get("/login")
            with self.client.session_transaction() as session:
                headers["X-CSRF-Token"]=session["csrf_token"]
            self.assertEqual(call("signin").status_code,200)

    def test_reset(self):
        self.register()
        with patch("auth.send_email") as send:
            self.post("/forgot-password",email="test@example.invalid")
            path="/reset-password?token="+send.call_args.args[-1]
        self.assertEqual(self.post(path,password="NewPassword1!").status_code,200)
        self.assertEqual(self.post(path,password="NewPassword1!").status_code,400)
        self.assertEqual(self.client.get("/").status_code,303)
        self.assertEqual(self.post("/login",email="test@example.invalid",password="NewPassword1!").status_code,303)
