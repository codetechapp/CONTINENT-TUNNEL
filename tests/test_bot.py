"""Tests du bot Telegram avec une API telebot simulee (aucun reseau)."""
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="continent-bot-test-")
os.environ["CONTINENT_DATA_DIR"] = os.path.join(TMP, "etc")
os.environ["CONTINENT_DB"] = os.path.join(TMP, "etc", "continent.db")
os.environ["CONTINENT_XRAY_CONFIG"] = os.path.join(TMP, "xray", "config.json")
os.environ["CONTINENT_XRAY_DIR"] = os.path.join(TMP, "xray")
os.environ["CONTINENT_NGINX_ROUTES"] = os.path.join(TMP, "nginx", "routes.conf")
os.environ["CONTINENT_NGINX_CERT"] = os.path.join(TMP, "xray", "xray.crt")
os.environ["CONTINENT_NGINX_KEY"] = os.path.join(TMP, "xray", "xray.key")
os.environ["CONTINENT_PANEL_DIR"] = os.path.join(TMP, "panel")
os.environ["CONTINENT_BOT_DIR"] = os.path.join(TMP, "bot")
os.environ["CONTINENT_BACKUP_DIR"] = os.path.join(TMP, "backups")
os.environ["CONTINENT_NO_RESTART"] = "1"
os.environ["CONTINENT_NO_SYNC"] = "1"
os.environ["CONTINENT_BOT_TEST"] = "1"
os.environ["CONTINENT_LICENSE_BASE_URL"] = "file:///" + ROOT.replace("\\", "/") + "/tests/fixtures/source_a"
os.environ["CONTINENT_PUBLIC_IP"] = "107.175.221.209"
os.makedirs(os.environ["CONTINENT_BOT_DIR"], exist_ok=True)
import json
with open(os.path.join(os.environ["CONTINENT_BOT_DIR"], "config.json"), "w") as f:
    json.dump({"bot_token": "123:TEST", "super_admin": 900}, f)

sys.path.insert(0, os.path.join(ROOT, "module"))
sys.path.insert(0, os.path.join(ROOT, "menu"))


class FakeUser:
    def __init__(self, uid, first_name="User", username=None):
        self.id = uid
        self.first_name = first_name
        self.last_name = ""
        self.username = username


class FakeChat:
    def __init__(self, cid):
        self.id = cid


class FakeMessage:
    def __init__(self, uid, text="", chat_id=None, content_type="text"):
        self.from_user = FakeUser(uid)
        self.chat = FakeChat(chat_id if chat_id is not None else uid)
        self.text = text
        self.content_type = content_type
        self.message_id = 1


class FakeCallback:
    def __init__(self, uid, data):
        self.id = "cb"
        self.from_user = FakeUser(uid)
        self.data = data
        self.message = FakeMessage(uid, "")
        self.message.content_type = "text"
        self.message.chat.id = uid


class FakeBot:
    def __init__(self, token):
        self.token = token
        self.sent = []
        self.events = []
        self.edits = []
        self.answers = []
        self.next_steps = []
        self.message_handlers = []
        self.callback_handlers = []
        self.fail_send = None
        self.fail_chat = None
        self.polling = False

    def message_handler(self, **kw):
        def deco(fn):
            self.message_handlers.append((kw, fn))
            return fn
        return deco

    def callback_query_handler(self, **kw):
        def deco(fn):
            self.callback_handlers.append((kw, fn))
            return fn
        return deco

    def send_message(self, chat_id, text, parse_mode=None, reply_markup=None):
        if self.fail_send and (self.fail_chat is None or chat_id == self.fail_chat):
            raise RuntimeError(self.fail_send)
        ev = {"chat_id": chat_id, "text": text, "markup": reply_markup}
        self.sent.append(ev)
        self.events.append(ev)
        return FakeMessage(0, text, chat_id)

    def edit_message_text(self, text, chat_id=None, message_id=None, parse_mode=None, reply_markup=None):
        ev = {"chat_id": chat_id, "text": text, "markup": reply_markup}
        self.edits.append(ev)
        self.events.append(ev)

    def delete_message(self, chat_id, message_id):
        pass

    def answer_callback_query(self, cid, text=None):
        self.answers.append(text)

    def register_next_step_handler(self, msg, fn, *args):
        self.next_steps.append((msg.chat.id, fn, args))

    def send_photo(self, *a, **k):
        self.sent.append({"chat_id": a[0], "text": a[1], "markup": k.get("reply_markup")})

    def reply_to(self, message, text, parse_mode=None):
        self.sent.append({"chat_id": message.chat.id, "text": text, "markup": None})

    def infinity_polling(self):
        self.polling = True

    # --- simulation ---
    def take_next(self, chat_id):
        for i, (cid, fn, args) in enumerate(self.next_steps):
            if cid == chat_id:
                del self.next_steps[i]
                return fn, args
        return None, None

    def dispatch_message(self, msg):
        fn, args = self.take_next(msg.chat.id)
        if fn:
            return fn(msg, *args)
        for kw, handler in self.message_handlers:
            cmds = kw.get("commands")
            if cmds:
                if msg.text.startswith("/") and msg.text.split()[0][1:] in cmds:
                    return handler(msg)
                continue
            if kw.get("content_types") and msg.content_type not in kw["content_types"]:
                continue
            f = kw.get("func")
            if f and not f(msg):
                continue
            return handler(msg)

    def dispatch_callback(self, call):
        for kw, handler in self.callback_handlers:
            f = kw.get("func")
            if f is None or f(call):
                return handler(call)


fake_telebot = types.ModuleType("telebot")
fake_telebot.TeleBot = FakeBot
types_ = types.ModuleType("telebot.types")


class InlineKeyboardButton:
    def __init__(self, text, callback_data=None):
        self.text = text
        self.callback_data = callback_data


class InlineKeyboardMarkup:
    def __init__(self):
        self.rows = []

    def add(self, *buttons):
        if len(buttons) == 1 and isinstance(buttons[0], InlineKeyboardButton):
            self.rows.append([buttons[0]])
        else:
            self.rows.append(list(buttons))


types_.InlineKeyboardButton = InlineKeyboardButton
types_.InlineKeyboardMarkup = InlineKeyboardMarkup
fake_telebot.types = types_
sys.modules["telebot"] = fake_telebot
sys.modules["telebot.types"] = types_

import continent_core as core
import license_core
import store
import xray_core
import continentbot as botmod

_lic_fixture = license_core.check(key="TESTT-TESTT-TESTT-TESTT-TESTT", force_remote=True)
assert _lic_fixture.get("valid"), _lic_fixture


def buttons(markup):
    out = {}
    for row in markup.rows:
        for b in row:
            out[b.callback_data] = b.text
    return out


class BotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bot = botmod.bot
        store.init_db()
        xray_core.ensure_defaults()
        botmod.botmod = botmod
        # moteur SSH simule
        class FakeSSH:
            users = {}
            def create_ssh_account(self, username, password, days, created_by_id=None):
                self.users[username] = password
                return True, "ok"
            def delete_ssh_account(self, username):
                self.users.pop(username, None)
                return True, "ok"
            def lock_ssh_account(self, username): return True, "ok"
            def unlock_ssh_account(self, username): return True, "ok"
            def set_ssh_expiry(self, username, expiry): return True, "ok"
            def reset_ssh_password(self, username, password): return True, "ok"
        core.ssh_core = FakeSSH()

    def sent_to(self, chat_id):
        return [m for m in self.bot.events if m["chat_id"] == chat_id]

    def last_to(self, chat_id):
        s = self.sent_to(chat_id)
        return s[-1] if s else None

    def test_01_first_visit_single_notification(self):
        self.bot.sent.clear()
        msg = FakeMessage(501, "/start")
        msg.from_user = FakeUser(501, "Alice", "alice")
        self.bot.dispatch_message(msg)
        row = core.get_tg_user(501)
        self.assertIsNotNone(row)
        self.assertEqual(row["first_name"], "Alice")
        self.assertEqual(row["notified"], 1)
        admin_msgs = [m for m in self.sent_to(900) if "Nouvel utilisateur" in m["text"]]
        self.assertEqual(len(admin_msgs), 1)
        # deuxieme visite : pas de nouvelle notification
        self.bot.dispatch_message(FakeMessage(501, "/start"))
        admin_msgs = [m for m in self.sent_to(900) if "Nouvel utilisateur" in m["text"]]
        self.assertEqual(len(admin_msgs), 1)
        self.assertEqual(core.get_tg_user(501)["notified"], 1)
        # vue non autorisee
        self.assertIn("Accès restreint", self.last_to(501)["text"])

    def test_02_access_request_and_accept(self):
        self.bot.sent.clear()
        # demande
        self.bot.dispatch_callback(FakeCallback(501, "ask_access"))
        msg = FakeMessage(501, "Bonjour, je souhaite un acces")
        self.bot.dispatch_message(msg)
        admin_msgs = self.sent_to(900)
        self.assertTrue(any("Nouvelle demande d'accès" in m["text"] for m in admin_msgs))
        reqs = store.query("SELECT * FROM access_requests WHERE tg_id=501 AND status='pending'")
        self.assertEqual(len(reqs), 1)
        rid = reqs[0]["id"]
        self.assertIsNone(core.tg_role(501))
        # acceptation par le proprietaire (900 = super admin)
        self.bot.dispatch_callback(FakeCallback(900, "ar:%d:1" % rid))
        self.assertEqual(core.tg_role(501)["role"], "reseller")
        self.assertIsNotNone(store.get_user("tg501"))
        # deuxieme clic : deja traitee
        self.bot.dispatch_callback(FakeCallback(900, "ar:%d:1" % rid))
        self.assertTrue(any("déjà" in (a or "") or "introuvable" in (a or "") or "traitée" in (a or "")
                            for a in self.bot.answers))
        # l'utilisateur a recu la confirmation
        self.assertTrue(any("acceptée" in m["text"] for m in self.sent_to(501)))

    def test_03_owner_creates_vmess_account(self):
        self.bot.sent.clear()
        self.bot.dispatch_callback(FakeCallback(900, "add:vmess"))
        last = self.last_to(900)
        # plusieurs configs vmess -> choix
        btns = buttons(last["markup"])
        cfg_keys = [k for k in btns if k.startswith("cfgsel:vmess:")]
        self.assertTrue(cfg_keys)
        self.bot.dispatch_callback(FakeCallback(900, cfg_keys[0]))
        self.bot.dispatch_message(FakeMessage(900, "botuser"))
        self.bot.dispatch_message(FakeMessage(900, "5"))
        self.assertTrue(store.find_account("botuser", "vmess"))
        texts = "\n".join(m["text"] for m in self.sent_to(900))
        self.assertIn("vmess://", texts)
        self.assertIn("botuser", texts)
        # mauvais nom refuse puis retour
        self.bot.dispatch_callback(FakeCallback(900, "add:ssh"))
        self.bot.dispatch_message(FakeMessage(900, "x; rm -rf /"))
        self.assertNotIn("x; rm -rf /", "".join(store.query("SELECT username FROM clients") and
                                                [r["username"] for r in store.query("SELECT username FROM clients")]))
        self.bot.dispatch_message(FakeMessage(900, "botssh"))
        self.bot.dispatch_message(FakeMessage(900, "pass1234"))
        self.bot.dispatch_message(FakeMessage(900, "7"))
        self.assertTrue(store.find_account("botssh", "ssh"))

    def test_04_list_detail_suspend_resume_delete(self):
        self.bot.sent.clear()
        self.bot.dispatch_callback(FakeCallback(900, "ls:vmess"))
        last = self.last_to(900)
        btns = buttons(last["markup"])
        detail_keys = [k for k in btns if k.startswith("dt:")]
        self.assertTrue(detail_keys)
        acct = store.find_account("botuser", "vmess")
        self.bot.dispatch_callback(FakeCallback(900, "dt:%d" % acct["id"]))
        self.assertTrue(any("vmess://" in m["text"] for m in self.sent_to(900)))
        # suspension / reactivation
        self.bot.dispatch_callback(FakeCallback(900, "sp:%d" % acct["id"]))
        self.assertEqual(core.account_detail({"username": "owner", "role": "owner", "status": "active"},
                                             "vmess", "botuser", acct["config_id"])[1]["status"], "suspended")
        self.bot.dispatch_callback(FakeCallback(900, "rs:%d" % acct["id"]))
        det = core.account_detail({"username": "owner", "role": "owner", "status": "active"},
                                  "vmess", "botuser", acct["config_id"])[1]
        self.assertEqual(det["status"], "active")
        # quota
        self.bot.dispatch_callback(FakeCallback(900, "qt:%d" % acct["id"]))
        self.bot.dispatch_message(FakeMessage(900, "250"))
        det = core.account_detail({"username": "owner", "role": "owner", "status": "active"},
                                  "vmess", "botuser", acct["config_id"])[1]
        self.assertEqual(det["quota_bytes"], 250 * 1024 * 1024)
        # renouvellement
        self.bot.dispatch_callback(FakeCallback(900, "rn:%d" % acct["id"]))
        self.bot.dispatch_message(FakeMessage(900, "4"))
        # suppression avec confirmation
        self.bot.dispatch_callback(FakeCallback(900, "dl:%d" % acct["id"]))
        self.bot.dispatch_callback(FakeCallback(900, "dlc:%d" % acct["id"]))
        self.assertIsNone(store.find_account("botuser", "vmess"))
        # reseller ne peut pas gerer un compte d'un autre
        self.assertIsNotNone(store.find_account("botssh", "ssh"))
        self.bot.dispatch_callback(FakeCallback(501, "dl:%d" % store.find_account("botssh", "ssh")["id"]))
        self.bot.dispatch_callback(FakeCallback(501, "dlc:%d" % store.find_account("botssh", "ssh")["id"]))
        self.assertIsNotNone(store.find_account("botssh", "ssh"))

    def test_05_search_and_proto_limits(self):
        self.bot.sent.clear()
        self.bot.dispatch_callback(FakeCallback(900, "sr:ssh"))
        self.bot.dispatch_message(FakeMessage(900, "botssh"))
        self.assertTrue(any("Résultats" in m["text"] for m in self.sent_to(900)))
        btns = buttons(self.last_to(900)["markup"])
        self.assertTrue(any(k.startswith("dt:") for k in btns),
                        (self.last_to(900)["text"][:120], btns,
                         [m["text"][:60] for m in self.sent_to(900)[-4:]]))
        # utilisateur non autorise ne recoit pas le menu
        self.bot.dispatch_callback(FakeCallback(777, "p:vless"))
        self.assertEqual(core.tg_role(777), None)
        # reseller ne voit que ses comptes
        self.bot.dispatch_callback(FakeCallback(501, "ls:ssh"))
        btns = buttons(self.last_to(501)["markup"])
        self.assertFalse(any(k.startswith("dt:") for k in btns))

    def test_06_messaging_open_send_failure_close(self):
        self.bot.sent.clear()
        # ouverture conversation avec 501
        self.bot.dispatch_callback(FakeCallback(900, "mconv:501"))
        st = botmod.send_state.get(900)
        self.assertIsNotNone(st)
        cid = st["conv_id"]
        # envoi reussi
        self.bot.fail_send = None
        self.bot.dispatch_message(FakeMessage(900, "Salut, comment vas-tu ?"))
        msgs = store.query("SELECT * FROM messages WHERE conv_id=? ORDER BY id", (cid,))
        self.assertEqual(msgs[-1]["text"], "Salut, comment vas-tu ?")
        self.assertEqual(msgs[-1]["delivered"], 1)
        self.assertTrue(any("livré" in m["text"] for m in self.sent_to(900)))
        # echec d'envoi (utilisateur a bloque le bot)
        self.bot.fail_send = "Forbidden: bot was blocked by the user"
        self.bot.fail_chat = 501
        self.bot.dispatch_message(FakeMessage(900, "Message bloque"))
        msgs = store.query("SELECT * FROM messages WHERE conv_id=? ORDER BY id", (cid,))
        self.assertEqual(msgs[-1]["delivered"], 0)
        self.assertEqual(core.get_tg_user(501)["blocked"], 1)
        self.assertTrue(any("non livré" in m["text"] for m in self.sent_to(900)))
        self.bot.fail_send = None
        self.bot.fail_chat = None
        # l'utilisateur repond (message entrant)
        self.bot.dispatch_message(FakeMessage(501, "Je vais bien merci"))
        msgs = store.query("SELECT * FROM messages WHERE conv_id=? ORDER BY id", (cid,))
        self.assertEqual(msgs[-1]["direction"], "in")
        self.assertEqual(msgs[-1]["text"], "Je vais bien merci")
        # fermer la conversation
        self.bot.dispatch_callback(FakeCallback(900, "mclose:%d" % cid))
        self.assertNotIn(900, botmod.send_state)
        conv = store.query_one("SELECT * FROM conversations WHERE id=?", (cid,))
        self.assertEqual(conv["status"], "closed")
        ok, msg = core.conv_can_send({"username": "owner", "role": "owner", "status": "active"}, cid)
        self.assertFalse(ok)
        # apres fermeture, un texte de l'admin n'est plus envoye a l'ancien destinataire
        before = len([m for m in self.sent_to(501)])
        self.bot.dispatch_message(FakeMessage(900, "Ne doit pas partir"))
        self.assertEqual(len([m for m in self.sent_to(501)]), before)
        # nouvel message utilisateur : nouvelle conversation
        self.bot.dispatch_message(FakeMessage(501, "Nouveau sujet"))
        newc = core.conv_get_for_user(501)
        self.assertNotEqual(newc["id"], cid)

    def test_07_admin_roles_and_requests_panel(self):
        # owner liste les utilisateurs telegram et change un role
        self.bot.dispatch_callback(FakeCallback(900, "admins"))
        self.assertTrue(any("Utilisateurs Telegram" in m["text"] for m in self.sent_to(900)))
        self.bot.dispatch_callback(FakeCallback(900, "setr:501:admin"))
        self.assertEqual(core.tg_role(501)["role"], "admin")
        # un non-owner ne peut pas promouvoir
        self.bot.dispatch_callback(FakeCallback(501, "setr:501:owner"))
        self.assertEqual(core.tg_role(501)["role"], "admin")
        # revoquer
        self.bot.dispatch_callback(FakeCallback(900, "revoke:501"))
        self.assertIsNone(core.tg_role(501))


if __name__ == "__main__":
    unittest.main(verbosity=2)
