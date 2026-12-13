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
        config = patch.dict(app.app.config, TESTING=True, DATABASE=Path(self.temp.name)/"isolated.db")
        config.start()
        self.addCleanup(config.stop)
        with app.app.app_context():
            storage.setup()
        self.client = app.app.test_client()
        self.today = date.today().isoformat()

    def post(self, path, **fields):
        with self.client.session_transaction() as session:
            fields["token"] = session["token"]
        return self.client.post(path,data=fields)

    def register(self, email="test@example.invalid"):
        self.client.get("/account/register")
        with patch("providers.mail_enabled",return_value=True), patch("providers.send") as send:
            self.post("/account/register",email=email)
            code = send.call_args.args[2]
        data = dict(code=code,password="Example123!",confirm="Example123!",adult="on")
        self.assertEqual(self.post("/account/verify",**data).status_code,400)
        self.assertEqual(self.post("/account/verify",terms="on",**data).status_code,303)
        self.assertEqual(self.post("/account/verify",terms="on",**data).status_code,400)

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

