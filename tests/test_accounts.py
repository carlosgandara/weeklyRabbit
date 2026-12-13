from contextlib import closing
from pathlib import Path
import tempfile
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
        self.today = date.today().isoformat()

    def post(self, path, **fields):
        with self.client.session_transaction() as session:
            fields["token"] = session["csrf_token"]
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

    def test_ownership(self):
        self.assertEqual(self.client.get("/").status_code,303)
        self.register()
        self.post("/week",action="create",unit="pages",target=5,name="Private")
        self.post("/",action="log",id=1,day=self.today,amount=2)
        self.assertIn(b"Private",self.client.get("/journal").data)
        self.post("/you",action="logout")
        self.register("other@example.invalid")
        for path in ("/","/week","/journal","/accomplishments","/you"):
            page = self.client.get(path)
            self.assertEqual(page.status_code,200)
            self.assertNotIn(b"Private",page.data)
        self.assertEqual(self.post("/",action="log",id=1,day=self.today,amount=2).status_code,400)
        self.assertEqual(self.post("/week",action="archive",id=1).status_code,404)
        self.post("/journal",action="undo",id=1)
        self.post("/you",action="logout")
        self.client.get("/account/login")
        self.post("/account/login",email="test@example.invalid",password="Example123!")
        self.assertIn(b"2 pages",self.client.get("/journal").data)

    def test_edit_restore(self):
        self.register()
        self.post("/week",action="create",name="Walk",unit="visits",target=3,repeat="on")
        self.post("/week",action="edit",id=1,name="Gym",target=5,color="#abcffa",repeat="on")
        self.assertIn(b"5 visits left",self.client.get("/").data)
        self.post("/week",action="archive",id=1)
        self.assertNotIn(b"Gym",self.client.get("/").data)
        self.post("/week",action="restore",id=1)
        self.assertIn(b"Gym",self.client.get("/").data)
        self.assertEqual(self.post("/you",action="delete",current="Example123!").status_code,400)
        self.assertEqual(self.post("/you",action="delete",current="Example123!",confirm_delete="on").status_code,303)
        self.assertEqual(self.client.get("/").status_code,303)


    def test_backup_preview_and_csv(self):
        import io
        self.register()
        self.post("/week",action="create",name="Read",unit="pages",target=3)
        self.post("/",action="log",id=1,day=self.today,amount=2)
        data=self.client.get("/backup").data
        self.assertTrue(data.startswith(b"SQLite format"))
        self.assertNotIn(b"example.invalid",data)
        def upload(action):
            return self.post("/import", action=action, agree="on", file=(io.BytesIO(data),"test.sqlite"))
        self.assertEqual(upload("preview").status_code,200)
        self.assertEqual(upload("replace").status_code,409)
        self.client.get("/backup")
        self.post("/",action="log",id=1,day=self.today,amount=1)
        self.assertEqual(upload("replace").status_code,409)
        self.client.get("/backup")
        self.assertEqual(upload("replace").status_code,200)
        self.assertIn(b"2 pages",self.client.get("/journal").data)
        self.assertIn(b"Read,pages,2",self.client.get("/report?csv=1").data)
        self.post("/you",action="logout")
        self.register("other@example.invalid")
        self.assertEqual(upload("preview").status_code,400)
        self.assertNotIn(b"Read,pages",self.client.get("/report?csv=1").data)

    def test_google_identity(self):
        self.register()
        self.post("/you",action="logout")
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
