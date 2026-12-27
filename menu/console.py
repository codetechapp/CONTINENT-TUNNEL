#!/usr/bin/env python3
"""CONTINENT TUNNEL - Console terminal (proprietaire du VPS).

Interface unique pour le terminal : cadres alignes, adaptation a la largeur,
repli ASCII si Unicode indisponible. Toutes les actions passent par le backend
commun (continent_core), comme le panel web et le bot Telegram.
"""
import os
import shutil
import subprocess
import sys
import textwrap

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(BASE_DIR, "modules"), os.path.join(BASE_DIR, "lib"),
           os.path.join(BASE_DIR, "module"),
           os.path.join(os.path.dirname(BASE_DIR), "module"),
           "/opt/continent/lib", os.environ.get("CONTINENT_LIB", "")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import backup_core
import configs_core
import continent_core as core
import ports_core
import store
import xray_conf


# ---------------------------------------------------------------------------
# Cadres : largeur adaptative, Unicode ou ASCII
# ---------------------------------------------------------------------------

def use_unicode():
    if os.environ.get("CONTINENT_ASCII") == "1":
        return False
    if os.environ.get("CONTINENT_UNICODE") == "1":
        return True
    enc = (getattr(sys.stdout, "encoding", "") or "").lower()
    lang = " ".join(os.environ.get(k, "") for k in ("LC_ALL", "LC_CTYPE", "LANG")).lower()
    if os.name == "nt":
        return "utf" in enc or "utf" in lang
    return "utf" in enc or "utf" in lang or os.environ.get("TERM", "") not in ("", "dumb")


def term_width():
    forced = os.environ.get("CONTINENT_TERM_WIDTH")
    if forced and forced.isdigit():
        cols = int(forced)
    else:
        cols = shutil.get_terminal_size((80, 24)).columns
    return max(42, min(cols - 2, 78))


def use_color():
    if os.environ.get("CONTINENT_NO_COLOR") == "1":
        return False
    if os.environ.get("CONTINENT_COLOR") == "1":
        return True
    return bool(getattr(sys.stdout, "isatty", lambda: False)())


LN = "\033[38;5;39m"
BG = "\033[48;5;24m"
NC = "\033[0m"
GR = "\033[38;5;82m"
RD = "\033[38;5;203m"
YL = "\033[38;5;220m"

GLYPHS = {
    "utf": {"tl": "┏", "tr": "┓", "bl": "┗", "br": "┛", "h": "━", "v": "┃",
            "ml": "●", "mr": "●", "dot": "•", "check": "☑"},
    "ascii": {"tl": "+", "tr": "+", "bl": "+", "br": "+", "h": "-", "v": "|",
              "ml": "*", "mr": "*", "dot": "-", "check": "[x]"},
}


def _g():
    return GLYPHS["utf"] if use_unicode() else GLYPHS["ascii"]


def _paint(code, text):
    return (code + text + NC) if use_color() else text


def visible_len(text):
    """Longueur visible (sans sequences ANSI)."""
    out = 0
    i = 0
    while i < len(text):
        if text[i] == "\033":
            j = text.find("m", i)
            i = (j + 1) if j != -1 else len(text)
            continue
        out += 1
        i += 1
    return out


def strip_ansi(text):
    out = []
    i = 0
    while i < len(text):
        if text[i] == "\033":
            j = text.find("m", i)
            i = (j + 1) if j != -1 else len(text)
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def wrap_line(text, width):
    text = str(text)
    if not text:
        return [""]
    parts = []
    for raw in text.split("\n"):
        if visible_len(raw) <= width:
            parts.append(raw)
        else:
            parts.extend(textwrap.wrap(raw, width=width, break_long_words=True,
                                       break_on_hyphens=False, replace_whitespace=False) or [""])
    return parts


def box_lines(title, lines, width=None, color=None):
    """Construit un cadre parfaitement aligne. Toutes les lignes ont la meme largeur."""
    g = _g()
    width = max(42, int(width or term_width()))
    inner = width - 4
    color = color if color is not None else LN
    top_label = " %s " % str(title).strip() if str(title).strip() else ""
    if len(top_label) > inner:
        top_label = top_label[:inner]
    fill = width - 2 - len(top_label)
    top = g["tl"] + g["h"] * (fill // 2) + top_label + g["h"] * (fill - fill // 2) + g["tr"]
    out = [_paint(color, top)]
    for raw in lines:
        for piece in wrap_line(raw, inner):
            pad = inner - visible_len(piece)
            out.append(_paint(color, g["v"]) + " " + piece + " " * max(0, pad) + " "
                       + _paint(color, g["v"]))
    out.append(_paint(color, g["bl"] + g["h"] * (width - 2) + g["br"]))
    return out


def rule_line(text, width=None):
    g = _g()
    width = max(42, int(width or term_width()))
    label = " %s " % str(text).strip()
    if len(label) > width - 4:
        label = label[:width - 4]
    rest = width - 2 - len(label)
    line = g["ml"] + g["h"] * (rest // 2) + label + g["h"] * (rest - rest // 2) + g["mr"]
    return _paint(LN, line)


def clear_screen():
    if getattr(sys.stdout, "isatty", lambda: False)():
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()


def show(title, lines, footer_text="CONTINENT TUNNEL", clear=False, color=None):
    if clear:
        clear_screen()
    for l in box_lines(title, lines, color=color):
        print(l)
    if footer_text:
        print(rule_line(footer_text))


def error_box(msg):
    show("ERREUR", [str(msg)], color=RD)
    pause()


class ConsoleExit(Exception):
    """Fin de l'entree standard (EOF) ou interruption clavier."""


def pause(msg="Appuyez sur Entree pour continuer..."):
    try:
        input("\n" + msg)
    except (EOFError, KeyboardInterrupt):
        raise ConsoleExit()


def ask(label, default=None, required=True):
    suffix = " [%s]" % default if default not in (None, "") else ""
    while True:
        try:
            val = input("  %s%s : " % (label, suffix)).strip()
        except (EOFError, KeyboardInterrupt):
            raise ConsoleExit()
        if not val:
            val = default if default is not None else ""
        if val or not required:
            return val
        print("  " + _paint(RD, "Valeur requise."))


def ask_int(label, default=None, minimum=None, maximum=None):
    while True:
        raw = ask(label, default)
        try:
            val = int(raw)
        except (TypeError, ValueError):
            print("  " + _paint(RD, "Nombre entier attendu."))
            continue
        if minimum is not None and val < minimum:
            print("  " + _paint(RD, "Minimum : %d" % minimum))
            continue
        if maximum is not None and val > maximum:
            print("  " + _paint(RD, "Maximum : %d" % maximum))
            continue
        return val


def ask_yes(label):
    try:
        return input("  %s (oui/non) : " % label).strip().lower() in ("o", "oui", "y", "yes")
    except (EOFError, KeyboardInterrupt):
        raise ConsoleExit()


def choose(title, options, footer="CONTINENT TUNNEL"):
    """Affiche un menu numerote et retourne la valeur choisie (ou None)."""
    show(title, options, footer_text=footer)
    raw = ask("Votre choix", required=True)
    try:
        idx = int(raw)
    except ValueError:
        return None
    if 1 <= idx <= len(options):
        return idx
    return None


class Console:
    def __init__(self):
        store.init_db()
        self.actor = {"username": os.environ.get("CONTINENT_ACTOR", "root"),
                      "role": "owner", "status": "active"}

    # ---- outils ----
    def call(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PermissionError as exc:
            error_box("Acces refuse: %s" % exc)
            return None
        except Exception as exc:
            error_box("Erreur: %s" % exc)
            return None

    def header(self):
        domain = store.get_setting("domain", "") or "(non defini)"
        st = store.query_one(
            "SELECT COUNT(*) AS n FROM clients WHERE status='active'")["n"]
        return [
            "Domaine : %s" % domain,
            "Comptes actifs : %s   |   Configurations : %s" % (
                st, store.query_one("SELECT COUNT(*) AS n FROM configs")["n"]),
            "Session : proprietaire du VPS (%s)" % self.actor["username"],
        ]

    # ---- menu principal ----
    def main_menu(self):
        while True:
            clear_screen()
            show("CONTINENT TUNNEL - MENU PRINCIPAL", self.header())
            labels = [
                "SSH / WebSocket", "VLESS", "VMess", "Trojan", "Shadowsocks",
                "SOCKS", "HTTP Proxy", "WireGuard", "Hysteria 2", "MASQUE",
                "ZIVPN", "UDP Custom", "Tous les comptes",
                "Configurations (ports / PATH)", "Ports & pare-feu",
                "Utilisateurs, roles & quotas", "Services", "Panel web",
                "Bot Telegram", "Journaux", "Sauvegardes & restauration",
                "Domaine", "Mise a jour", "Rollback", "Desinstallation",
                "Redemarrer le VPS",
            ]
            protos = ["ssh", "vless", "vmess", "trojan", "shadowsocks", "socks", "http",
                      "wireguard", "hysteria", "masque", "zivpn", "udp"]
            lines = []
            for i, name in enumerate(labels):
                lines.append("[%02d] %s" % (i + 1, name))
            lines.append("[00] Quitter")
            # Affichage sur deux colonnes si la largeur le permet.
            cols = []
            half = (len(lines) + 1) // 2
            left, right = lines[:half], lines[half:]
            w = (term_width() - 6) // 2
            for i in range(half):
                a = left[i]
                b = right[i] if i < len(right) else ""
                cols.append(a.ljust(w) + b)
            width = min(term_width(), 2 * w + 4)
            if width < 60:
                cols = lines
            show("MENU", cols, footer_text="🜲 PPS TECH 🜲 - Auto Script By Continent Team")
            raw = ask("Selection")
            try:
                opt = int(raw)
            except ValueError:
                continue
            if opt == 0:
                return
            if 1 <= opt <= len(protos):
                self.protocol_menu(protos[opt - 1])
            elif opt == 13:
                self.all_accounts_menu()
            elif opt == 14:
                self.configs_menu()
            elif opt == 15:
                self.ports_menu()
            elif opt == 16:
                self.users_menu()
            elif opt == 17:
                self.services_menu()
            elif opt == 18:
                self.panel_menu()
            elif opt == 19:
                self.bot_menu()
            elif opt == 20:
                self.logs_menu()
            elif opt == 21:
                self.backup_menu()
            elif opt == 22:
                self.domain_menu()
            elif opt == 23:
                self.delegate("/usr/local/sbin/update")
            elif opt == 24:
                self.delegate("/usr/local/sbin/rollback")
            elif opt == 25:
                if ask_yes("Supprimer CONTINENT TUNNEL et ses services ?"):
                    self.delegate("/usr/local/sbin/uninstall")
                else:
                    pause()
            elif opt == 26:
                if ask_yes("Redemarrer le VPS maintenant ?"):
                    if not store.NO_RESTART:
                        subprocess.run(["reboot"])
                    else:
                        pause("Mode test : redemarrage simule.")

    def delegate(self, script):
        if not os.path.exists(script):
            error_box("Commande introuvable: %s" % script)
            return
        subprocess.run(["bash", script])

    # ---- protocoles ----
    def protocol_menu(self, proto):
        while True:
            label = proto.upper()
            extra = []
            if proto in store.XRAY_PROTOS:
                cfgs = store.query("SELECT * FROM configs WHERE protocol=? AND enabled=1", (proto,))
                for c in cfgs:
                    extra.append("Config %s : %s/%s - %s" % (
                        c["name"], c["transport"], c["security"],
                        configs_core.describe_applied(configs_core.get_config(c["id"]))))
                if not cfgs:
                    extra.append("Aucune configuration active pour ce protocole.")
            elif proto == "ssh":
                extra.append("OpenSSH 22/tcp, Dropbear %s, WS 80/443, Stunnel 447/777/442" %
                             ",".join(map(str, ports_core.dropbear_ports())))
            elif proto == "zivpn":
                extra.append("ZIVPN UDP 5667")
            elif proto == "udp":
                extra.append("UDP Custom 36712 (identifiants SSH)")
            opts = [
                "Creer un compte", "Lister les comptes", "Rechercher un compte",
                "Detail d'un compte", "Renouveler un compte",
                "Suspendre un compte", "Reactiver un compte", "Supprimer un compte",
                "Quota trafic d'un compte",
            ]
            if proto in store.SYS_PROTOS:
                opts.append("Changer le mot de passe d'un compte")
            opts.append("Retour au menu principal")
            idx = choose("PROTOCOLE %s" % label, extra + ["", *["[%02d] %s" % (i + 1, o) for i, o in enumerate(opts)]])
            if not idx:
                continue
            # index dans opts (les lignes extra et la ligne vide precedent)
            offset = len(extra) + 2
            sel = idx - offset
            if sel < 0 or sel >= len(opts):
                continue
            action = opts[sel]
            if action.startswith("Retour"):
                return
            self.protocol_action(proto, action)

    def _pick_account(self, proto, title):
        ok, rows = self.call(core.list_accounts, self.actor, proto=proto)
        if not rows:
            show(title, ["Aucun compte %s." % proto.upper()])
            pause()
            return None
        lines = []
        for i, a in enumerate(rows[:40]):
            lines.append("[%02d] %s | %s | %s | %s j" % (
                i + 1, a["username"], a["expiry"], a["status"], a["remaining_days"]))
        idx = choose(title, lines)
        if not idx:
            return None
        return rows[idx - 1]

    def _pick_config(self, proto):
        cfgs = store.query("SELECT * FROM configs WHERE protocol=? AND enabled=1 ORDER BY id", (proto,))
        if not cfgs:
            return None
        if len(cfgs) == 1:
            return cfgs[0]["id"]
        lines = ["[%02d] %s (%s/%s, %s)" % (
            i + 1, c["name"], c["transport"], c["security"], configs_core.describe_applied(c))
            for i, c in enumerate(cfgs)]
        idx = choose("CHOISIR UNE CONFIGURATION", lines)
        return cfgs[idx - 1]["id"] if idx else None

    def _show_detail(self, res):
        lines = ["Compte : %s (%s)" % (res["username"], res["proto"].upper()),
                 "Configuration : %s" % (res.get("config_name") or "-"),
                 "Expiration : %s (%s j restants)" % (res["expiry"], res["remaining_days"]),
                 "Statut : %s" % res["status"],
                 "Connexion : %s" % (res.get("connection") or "-"),
                 "Trafic : %.1f Mo%s" % (
                     (res["used_bytes"] or 0) / 1048576,
                     (" / %.1f Mo" % (res["quota_bytes"] / 1048576)) if res.get("quota_bytes") else " / illimite")]
        for k, v in (res.get("links") or {}).items():
            if v in (None, ""):
                continue
            if isinstance(v, (dict, list)):
                v = str(v)
            for line in wrap_line("%s: %s" % (k, v), term_width() - 6):
                lines.append(line)
        show("DETAIL DU COMPTE", lines)
        pause()

    def protocol_action(self, proto, action):
        if action == "Creer un compte":
            if proto in store.XRAY_CONFIG_ONLY:
                show("CREATION", ["Le protocole %s n'utilise pas de comptes." % proto.upper()])
                pause()
                return
            config_id = None
            if proto in store.XRAY_PROTOS:
                config_id = self._pick_config(proto)
                if not config_id:
                    show("CREATION", ["Aucune configuration %s active. Creez-en une d'abord." % proto.upper()])
                    pause()
                    return
            username = ask("Nom d'utilisateur")
            password = None
            if proto in store.SYS_PROTOS:
                password = ask("Mot de passe (4-64 caracteres ASCII)")
            days = ask_int("Duree en jours", default="30", minimum=1, maximum=3650)
            quota_mb = ask_int("Quota trafic en Mo (0 = illimite)", default="0", minimum=0)
            res = self.call(core.create_account, self.actor, proto, username, days,
                            password=password, config_id=config_id,
                            quota_bytes=quota_mb * 1048576)
            if not isinstance(res, tuple):
                return
            ok, data = res
            if not ok:
                show("ECHEC", [str(data)], color=RD)
                pause()
                return
            count = store.query_one("SELECT COUNT(*) AS n FROM clients")["n"]
            _ = count
            if proto in store.XRAY_PROTOS:
                c = store.query_one(
                    "SELECT * FROM clients WHERE proto=? AND username=? ORDER BY id DESC",
                    (proto, data["username"]))
                if c:
                    okd, d = self.call(core.account_detail, self.actor, proto, data["username"], c["config_id"])
                    if okd:
                        self._show_detail(d)
                        return
            lines = ["Compte %s (%s) cree." % (data.get("username"), proto.upper()),
                     "Expiration : %s" % (data.get("expiry") or "-")]
            if data.get("password"):
                lines.append("Mot de passe : %s" % data["password"])
                lines.append("(affiche une seule fois - non stocke en clair)")
            show("COMPTE CREE", lines, color=GR)
            pause()

        elif action == "Lister les comptes":
            ok, rows = self.call(core.list_accounts, self.actor, proto=proto)
            if rows is None:
                return
            lines = ["%s | %s | %s | %s j" % (a["username"], a["expiry"], a["status"],
                                              a["remaining_days"]) for a in rows] or ["Aucun compte."]
            show("COMPTES %s" % proto.upper(), lines)
            pause()

        elif action == "Rechercher un compte":
            term = ask("Recherche")
            ok, rows = self.call(core.list_accounts, self.actor, proto=proto, search=term)
            lines = ["%s | %s | %s" % (a["username"], a["expiry"], a["status"])
                     for a in (rows or [])] or ["Aucun resultat."]
            show("RECHERCHE", lines)
            pause()

        elif action == "Detail d'un compte":
            a = self._pick_account(proto, "DETAIL")
            if not a:
                return
            ok, res = self.call(core.account_detail, self.actor, proto, a["username"], a["config_id"])
            if ok:
                self._show_detail(res)
            else:
                show("ERREUR", [str(res)], color=RD)
                pause()

        elif action == "Renouveler un compte":
            a = self._pick_account(proto, "RENOUVELER")
            if not a:
                return
            days = ask_int("Jours a ajouter", default="30", minimum=1, maximum=3650)
            ok, res = self.call(core.renew_account, self.actor, proto, a["username"], days, a["config_id"]) or (False, "Erreur")
            show("RENOUVELLEMENT", [str(res)], color=GR if ok else RD)
            pause()

        elif action == "Suspendre un compte":
            a = self._pick_account(proto, "SUSPENDRE")
            if a:
                ok, res = self.call(core.suspend_account, self.actor, proto, a["username"], a["config_id"]) or (False, "Erreur")
                show("SUSPENSION", [str(res)], color=GR if ok else RD)
                pause()

        elif action == "Reactiver un compte":
            a = self._pick_account(proto, "REACTIVER")
            if a:
                ok, res = self.call(core.resume_account, self.actor, proto, a["username"], a["config_id"]) or (False, "Erreur")
                show("REACTIVATION", [str(res)], color=GR if ok else RD)
                pause()

        elif action == "Supprimer un compte":
            a = self._pick_account(proto, "SUPPRIMER")
            if a and ask_yes("Supprimer definitivement %s (%s) ?" % (a["username"], proto.upper())):
                ok, res = self.call(core.delete_account, self.actor, proto, a["username"], a["config_id"]) or (False, "Erreur")
                show("SUPPRESSION", [str(res)], color=GR if ok else RD)
                pause()

        elif action == "Quota trafic d'un compte":
            a = self._pick_account(proto, "QUOTA TRAFIC")
            if a:
                mb = ask_int("Quota en Mo (0 = illimite)", default="0", minimum=0)
                ok, res = self.call(core.set_account_quota, self.actor, proto, a["username"],
                                    mb * 1048576, a["config_id"]) or (False, "Erreur")
                show("QUOTA", [str(res)], color=GR if ok else RD)
                pause()

        elif action == "Changer le mot de passe d'un compte":
            a = self._pick_account(proto, "MOT DE PASSE")
            if a:
                pw = ask("Nouveau mot de passe")
                ok, res = self.call(core.reset_account_password, self.actor, proto, a["username"],
                                    pw, a["config_id"]) or (False, "Erreur")
                show("MOT DE PASSE", [str(res)], color=GR if ok else RD)
                pause()

    def all_accounts_menu(self):
        term = ask("Filtrer par nom (vide = tous)", default="", required=False)
        ok, rows = self.call(core.list_accounts, self.actor, search=term or None)
        lines = ["%s/%s | %s | %s | %s" % (a["proto"], a["username"], a["config_name"] or "-",
                                           a["expiry"], a["status"]) for a in (rows or [])[:80]]
        show("TOUS LES COMPTES", lines or ["Aucun compte."])
        pause()

    # ---- configurations ----
    def configs_menu(self):
        while True:
            cfgs = configs_core.list_configs()
            lines = []
            for i, c in enumerate(cfgs):
                lines.append("[%02d] %s | %s/%s/%s | %s | %s | %s | %d compte(s)" % (
                    i + 1, c["name"], c["protocol"], c["transport"], c["security"],
                    configs_core.describe_applied(c), c["path"] or "(path vide)",
                    "active" if c["enabled"] else "desactivee", c["clients"]))
            opts = ["Creer une configuration", "Modifier une configuration",
                    "Changer un PATH", "Activer / desactiver", "Supprimer une configuration",
                    "Retour"]
            start = len(lines)
            lines += ["", *["[%02d] %s" % (i + 1, o) for i, o in enumerate(opts)]]
            idx = choose("CONFIGURATIONS XRAY", lines)
            if not idx:
                continue
            if idx > start + 1:
                action = opts[idx - start - 2]
                if action == "Retour":
                    return
                if action == "Creer une configuration":
                    self.config_create()
                elif action == "Modifier une configuration":
                    if cfgs:
                        cidx = ask_int("Numero de la configuration", minimum=1, maximum=len(cfgs))
                        self.config_edit(cfgs[cidx - 1])
                    else:
                        pause()
                elif action == "Changer un PATH":
                    if cfgs:
                        cidx = ask_int("Numero de la configuration", minimum=1, maximum=len(cfgs))
                        cfg = cfgs[cidx - 1]
                        newp = ask("Nouveau PATH (actuel: %s)" % (cfg["path"] or "vide"), default="", required=False)
                        ok, res = self.call(core.config_set_path, self.actor, cfg["id"], newp) or (False, "Erreur")
                        show("PATH", [str(res)], color=GR if ok else RD)
                        pause()
                    else:
                        pause()
                elif action == "Activer / desactiver":
                    if cfgs:
                        cidx = ask_int("Numero de la configuration", minimum=1, maximum=len(cfgs))
                        cfg = cfgs[cidx - 1]
                        ok, res = self.call(core.config_toggle, self.actor, cfg["id"],
                                            not cfg["enabled"]) or (False, "Erreur")
                        show("CONFIGURATION", [str(res)], color=GR if ok else RD)
                        pause()
                    else:
                        pause()
                elif action == "Supprimer une configuration":
                    if cfgs:
                        cidx = ask_int("Numero de la configuration", minimum=1, maximum=len(cfgs))
                        cfg = cfgs[cidx - 1]
                        if ask_yes("Supprimer %s et ses comptes du moteur ?" % cfg["name"]):
                            ok, res = self.call(core.config_delete, self.actor, cfg["id"], True) or (False, "Erreur")
                            show("SUPPRESSION", [str(res)], color=GR if ok else RD)
                            pause()
                    else:
                        pause()

    def _config_fields(self, cfg=None):
        c = cfg or {}
        cli = store.query("SELECT * FROM configs")
        proto_names = list(store.XRAY_MATRIX.keys())
        lines = ["[%02d] %s" % (i + 1, p) for i, p in enumerate(proto_names)]
        pidx = choose("PROTOCOLE XRAY", lines)
        if not pidx:
            return None
        protocol = proto_names[pidx - 1]
        matrix = store.XRAY_MATRIX[protocol]
        transports = list(matrix.keys())
        tlines = ["[%02d] %s" % (i + 1, t) for i, t in enumerate(transports)]
        tidx = choose("TRANSPORT (%s)" % protocol, tlines)
        if not tidx:
            return None
        transport = transports[tidx - 1]
        secs = list(matrix[transport])
        sidx = choose("SECURITE (%s + %s)" % (protocol, transport),
                      ["[%02d] %s" % (i + 1, s) for i, s in enumerate(secs)])
        if not sidx:
            return None
        security = secs[sidx - 1]
        name = ask("Nom de la configuration", default=c.get("name") or "%s-%s" % (protocol, transport))
        listen = ask("Adresse d'ecoute", default=c.get("listen") or "127.0.0.1")
        port = ask_int("Port Xray local", default=str(c.get("port") or 2080 + len(cli)), minimum=1, maximum=65535)
        expose_choice = choose("EXPOSITION", ["[01] Partage nginx (443/80 par PATH)",
                                              "[02] Directe (port Xray)"])
        expose = "nginx" if expose_choice == 1 else "direct"
        public_port = 443
        if expose == "nginx":
            pp = choose("PORT PUBLIC", ["[01] 443 (HTTPS)", "[02] 80 (HTTP)"])
            public_port = 443 if pp != 2 else 80
        path = ""
        if transport in ("websocket", "httpupgrade", "xhttp", "grpc", "masque"):
            path = ask("PATH / serviceName", default=c.get("path") or ("/" + name.lower().replace(" ", "-")))
        host = ask("Host HTTP (optionnel)", default=c.get("host") or "", required=False)
        sni = ask("SNI (optionnel)", default=c.get("sni") or "", required=False)
        domain = ask("Domaine (optionnel)", default=c.get("domain") or store.get_setting("domain", ""), required=False)
        flow = ""
        if protocol == "vless" and transport == "raw" and security in ("tls", "reality"):
            flow = "xtls-rprx-vision" if ask_yes("Activer XTLS Vision ?") else ""
        cert = key = ""
        if security == "tls":
            cert = ask("Certificat TLS", default=c.get("cert") or store.NGINX_CERT)
            key = ask("Cle TLS", default=c.get("key") or store.NGINX_KEY)
        extra = {}
        if security == "reality":
            extra["target"] = ask("REALITY target", default="www.microsoft.com:443")
            names = ask("REALITY serverNames (virgules)", default=extra["target"].split(":")[0])
            extra["server_names"] = [x.strip() for x in names.split(",") if x.strip()]
            priv = ask("REALITY privateKey (vide = auto)", default="", required=False)
            if priv:
                extra["private_key"] = priv
            sids = ask("REALITY shortIds (virgules, vide = auto)", default="", required=False)
            if sids:
                extra["short_ids"] = [x.strip() for x in sids.split(",") if x.strip()]
        if protocol == "shadowsocks":
            extra["method"] = ask("Methode Shadowsocks", default="aes-128-gcm")
        if protocol == "masque":
            extra["address"] = [ask("Adresse MASQUE", default="10.10.10.1/24")]
        if protocol == "tunnel":
            extra["address"] = ask("Adresse cible du tunnel", default="127.0.0.1")
            extra["rewrite_port"] = ask_int("Port cible du tunnel", default="0", minimum=0, maximum=65535)
            extra["network"] = ask("Reseau (tcp/udp/tcp,udp)", default="tcp")
        if transport == "xhttp":
            extra["xhttp_mode"] = ask("Mode XHTTP", default="auto")
        if transport == "mkcp":
            extra["seed"] = ask("Seed mKCP (optionnel)", default="", required=False)
        return {"id": c.get("id"), "name": name, "protocol": protocol, "transport": transport,
                "security": security, "listen": listen, "port": port, "path": path,
                "host": host, "sni": sni, "domain": domain, "flow": flow,
                "cert": cert, "key": key, "expose": expose, "public_port": public_port,
                "extra": extra}

    def config_create(self):
        data = self._config_fields()
        if not data:
            return
        res = self.call(core.config_save, self.actor, data)
        if not isinstance(res, tuple):
            return
        ok, r = res
        if ok:
            msg = r.get("message") if isinstance(r, dict) else r
            show("CONFIGURATION CREEE", [str(msg)], color=GR)
        else:
            show("ECHEC", [str(r)], color=RD)
        pause()

    def config_edit(self, cfg):
        lines = [
            "Configuration : %s" % cfg["name"],
            "Protocole : %s | Transport : %s | Securite : %s" %
            (cfg["protocol"], cfg["transport"], cfg["security"]),
            "Ecoute : %s:%s | Exposition : %s | PATH : %s" %
            (cfg["listen"], cfg["port"], cfg["expose"], cfg["path"] or "(vide)"),
        ]
        opts = ["Nom", "Port Xray local", "PATH", "Host", "SNI", "Domaine",
                "Certificat TLS", "Cle TLS", "Flow XTLS", "Retour"]
        lines += ["", *["[%02d] Modifier %s" % (i + 1, o) for i, o in enumerate(opts)]]
        idx = choose("MODIFIER LA CONFIGURATION", lines)
        if not idx or idx <= 5:
            return
        sel = idx - 6
        if sel >= len(opts) or opts[sel] == "Retour":
            return
        key = opts[sel]
        data = {}
        if key == "Nom":
            data["name"] = ask("Nouveau nom", default=cfg["name"])
        elif key == "Port Xray local":
            data["port"] = ask_int("Nouveau port local", default=str(cfg["port"]), minimum=1, maximum=65535)
        elif key == "PATH":
            data["path"] = ask("Nouveau PATH", default=cfg["path"] or "", required=False)
        elif key == "Host":
            data["host"] = ask("Host", default=cfg["host"] or "", required=False)
        elif key == "SNI":
            data["sni"] = ask("SNI", default=cfg["sni"] or "", required=False)
        elif key == "Domaine":
            data["domain"] = ask("Domaine", default=cfg["domain"] or "", required=False)
        elif key == "Certificat TLS":
            data["cert"] = ask("Certificat", default=cfg["cert"] or store.NGINX_CERT)
        elif key == "Cle TLS":
            data["key"] = ask("Cle", default=cfg["key"] or store.NGINX_KEY)
        elif key == "Flow XTLS":
            data["flow"] = ask("Flow (vide ou xtls-rprx-vision)", default=cfg["flow"] or "", required=False)
        data["id"] = cfg["id"]
        res = self.call(core.config_save, self.actor, data)
        if isinstance(res, tuple):
            ok, r = res
            show("MODIFICATION", [str(r)], color=GR if ok else RD)
            pause()

    # ---- ports ----
    def ports_menu(self):
        pm = self.call(core.port_matrix, self.actor)
        if not pm:
            return
        while True:
            ok, pm = self.call(core.port_matrix, self.actor) or (False, None)
            if not pm:
                return
            lines = ["Service | Port | Proto | Ecoute | Configure | En ecoute | Pare-feu"]
            for p in pm["ports"]:
                lines.append("%s | %s | %s | %s | %s | %s | %s" % (
                    p["service"], p["port"], p["proto"], p["listen"],
                    "oui" if p["configured"] else "non",
                    "oui" if p["listening"] else ("non" if pm["listening_check"] else "n/a"),
                    "ouvrir" if p["firewall"] else "local"))
            lines += ["", "Dropbear : %s (OpenSSH conserve 22/tcp)" %
                      ",".join(map(str, pm["dropbear_ports"]))]
            show("PORTS & PARE-FEU", lines)
            idx = choose("ACTIONS", ["[01] Verifier un port (conflits)",
                                     "[02] Configurer les ports Dropbear",
                                     "[03] Regles de pare-feu calculees",
                                     "[04] Retour"])
            if idx == 1:
                port = ask_int("Port", minimum=1, maximum=65535)
                proto = ask("Protocole reseau (tcp/udp)", default="tcp").lower()
                listen = ask("Adresse d'ecoute", default="0.0.0.0")
                ok, res = self.call(core.check_port, self.actor, port, proto, listen) or (False, None)
                if ok and res.get("free"):
                    show("PORT LIBRE", ["%d/%s sur %s est libre." % (port, proto, listen)], color=GR)
                elif ok:
                    show("CONFLITS", ["%s (%s/%s, %s)%s" % (
                        c["service"], c["port"], c["proto"], c["listen"],
                        " - partage possible via nginx" if c.get("can_share") else "")
                        for c in res["conflicts"]], color=RD)
                pause()
            elif idx == 2:
                val = ask("Ports Dropbear (virgules)", default=",".join(map(str, pm["dropbear_ports"])))
                ok, res = self.call(core.set_dropbear_ports, self.actor, val) or (False, "Erreur")
                show("DROPBEAR", [str(res)], color=GR if ok else RD)
                pause()
            elif idx == 3:
                show("PARE-FEU", [r["command"] for r in pm["firewall"]] or ["Aucune regle externe."])
                pause()
            elif idx == 4:
                return

    # ---- utilisateurs ----
    def _show_quota(self, username):
        q = store.quota_summary(username)
        if not q:
            return ["Utilisateur introuvable."]
        if q["unlimited"]:
            return ["%s (%s) | quota illimite | %d compte(s) actif(s)" % (
                username, q["role"], q["accounts_active"])]
        return ["%s (%s) | recu: %s j | distribue: %s j | restant: %s j | comptes: %s/%s | max/compte: %s j | expire: %s" % (
            username, q["role"], q["received_days"], q["allocated_days"], q["remaining_days"],
            q["accounts_active"], q["accounts_limit"], q["max_days"], q["expires_at"] or "jamais")]

    def users_menu(self):
        while True:
            ok, users = self.call(core.list_panel_users, self.actor) or (False, [])
            lines = []
            for u in users or []:
                q = u["quota"] or {}
                if q.get("unlimited"):
                    qtxt = "illimite"
                else:
                    qtxt = "recu %s / distribue %s / restant %s j ; comptes %s/%s" % (
                        q.get("received_days"), q.get("allocated_days"), q.get("remaining_days"),
                        q.get("accounts_active"), q.get("accounts_limit"))
                lines.append("%s | %s | %s | %s | %s" % (
                    u["username"], u["role"], u["status"], qtxt, u["expires_at"] or "jamais"))
            idx = choose("UTILISATEURS, ROLES & QUOTAS", lines + [
                "", "[01] Ajouter un utilisateur", "[02] Modifier (quota / duree / statut / mot de passe)",
                "[03] Supprimer un utilisateur", "[04] Retour"])
            if not idx:
                continue
            start = len(lines)
            sel = idx - start - 2
            if sel == 0:
                username = ask("Nom d'utilisateur")
                pw = ask("Mot de passe")
                ridx = choose("ROLE", ["[01] Revendeur", "[02] Sous-revendeur",
                                       "[03] Administrateur", "[04] Proprietaire", "[05] Client"])
                role = {1: "reseller", 2: "sub_reseller", 3: "admin", 4: "owner", 5: "client"}.get(ridx or 1, "reseller")
                max_days = ask_int("Duree max par compte (jours)", default="30", minimum=0)
                qd = ask_int("Quota jours (0 = illimite)", default="0", minimum=0)
                qa = ask_int("Quota comptes (0 = illimite)", default="0", minimum=0)
                exp = ask("Expiration AAAA-MM-JJ (optionnel)", default="", required=False)
                ok, res = self.call(core.admin_create_user, self.actor, {
                    "username": username, "password": pw, "role": role,
                    "max_days": max_days, "quota_days": qd, "quota_accounts": qa,
                    "expires_at": exp or None}) or (False, "Erreur")
                show("UTILISATEUR", [str(res)], color=GR if ok else RD)
                pause()
            elif sel == 1 and users:
                uname = ask("Nom de l'utilisateur a modifier", default=users[0]["username"])
                target = store.get_user(uname)
                if not target:
                    error_box("Utilisateur introuvable.")
                    continue
                fields = ["Nouveau mot de passe", "Role", "Duree max par compte",
                          "Quota jours", "Quota comptes", "Expiration", "Statut", "Retour"]
                fidx = choose("MODIFIER " + uname, ["[%02d] %s" % (i + 1, f) for i, f in enumerate(fields)])
                if not fidx or fields[fidx - 1] == "Retour":
                    continue
                f = fields[fidx - 1]
                data = {"username": uname}
                if f == "Nouveau mot de passe":
                    data["password"] = ask("Nouveau mot de passe")
                elif f == "Role":
                    ridx = choose("ROLE", ["[01] Revendeur", "[02] Sous-revendeur",
                                           "[03] Administrateur", "[04] Proprietaire", "[05] Client"])
                    data["role"] = {1: "reseller", 2: "sub_reseller", 3: "admin", 4: "owner", 5: "client"}.get(ridx or 1)
                elif f == "Duree max par compte":
                    data["max_days"] = ask_int("Duree max", default=str(target["max_days"]), minimum=0)
                elif f == "Quota jours":
                    data["quota_days"] = ask_int("Quota jours", default=str(target["quota_days"]), minimum=0)
                elif f == "Quota comptes":
                    data["quota_accounts"] = ask_int("Quota comptes", default=str(target["quota_accounts"]), minimum=0)
                elif f == "Expiration":
                    data["expires_at"] = ask("Expiration AAAA-MM-JJ (vide = aucune)",
                                             default=target["expires_at"] or "", required=False) or None
                elif f == "Statut":
                    sidx = choose("STATUT", ["[01] Actif", "[02] Desactive"])
                    data["status"] = "active" if sidx != 2 else "disabled"
                ok, res = self.call(core.admin_update_user, self.actor, uname, data) or (False, "Erreur")
                show("MODIFICATION", [str(res)], color=GR if ok else RD)
                pause()
            elif sel == 2 and users:
                uname = ask("Utilisateur a supprimer")
                if uname != self.actor["username"] and ask_yes("Supprimer %s ?" % uname):
                    ok, res = self.call(core.admin_delete_user, self.actor, uname) or (False, "Erreur")
                    show("SUPPRESSION", [str(res)], color=GR if ok else RD)
                    pause()
            elif sel == 3:
                return

    # ---- services ----
    def services_menu(self):
        while True:
            ok, st = self.call(core.system_status, self.actor) or (False, None)
            if not st:
                pause()
                return
            lines = ["%s : %s" % (k, v) for k, v in (st.get("services") or {}).items()]
            if st.get("domain"):
                lines.insert(0, "Domaine : %s" % st["domain"])
            idx = choose("SERVICES DU SERVEUR", lines + [
                "", "[01] Demarrer un service", "[02] Redemarrer un service",
                "[03] Arreter un service", "[04] Actualiser", "[05] Retour"])
            start = len(lines)
            sel = (idx - start - 2) if idx else -1
            if sel == 4:
                return
            if sel in (0, 1, 2):
                svc = ask("Service (%s)" % ", ".join(core.SRV_KEYS.keys()), default="xray")
                op = ("start", "restart", "stop")[sel]
                ok, res = self.call(core.service_action, self.actor, svc, op) or (False, "Erreur")
                show("SERVICE", [str(res)], color=GR if ok else RD)
                pause()

    # ---- panel / bot / logs / backups / domaine ----
    def panel_menu(self):
        ok, info = self.call(core.panel_info, self.actor) or (False, None)
        if not info:
            pause()
            return
        lines = ["URL : %s" % info["url"], "Ecoute locale : %s" % info["listen"],
                 "Fichier identifiants : %s" % (info["credentials_file"] or "non genere")]
        if info.get("credentials_file") and os.path.exists(info["credentials_file"]):
            try:
                with open(info["credentials_file"], "r", encoding="utf-8") as f:
                    for l in f.read().splitlines():
                        if l.strip():
                            lines.append(l.strip())
            except OSError:
                pass
        lines += ["", "Ces identifiants ne sont jamais exposes aux revendeurs ni au bot."]
        show("PANEL WEB", lines)
        pause()

    def bot_menu(self):
        cfg_path = os.path.join(store.BOT_DIR, "config.json")
        lines = []
        if os.path.exists(cfg_path):
            try:
                import json
                cfg = json.load(open(cfg_path, encoding="utf-8"))
                lines.append("Bot configure. Super admin : %s" % cfg.get("super_admin"))
                lines.append("Token : configure (non affiche)")
            except Exception:
                lines.append("Configuration bot illisible.")
        else:
            lines.append("Bot non configure. Utilisez l'option 15 du menu principal (continent_bot_panel).")
        if not store.NO_RESTART:
            res = subprocess.run(["systemctl", "is-active", "continentbot"],
                                 capture_output=True, text=True)
            lines.append("Service continentbot : %s" % (res.stdout.strip() or "inconnu"))
        lines.append("Configuration : /etc/continent_bot/config.json")
        show("BOT TELEGRAM", lines)
        pause()

    def logs_menu(self):
        idx = choose("JOURNAUX", ["[01] Xray erreurs", "[02] Xray acces", "[03] Nginx",
                                  "[04] Panel web", "[05] Bot Telegram", "[06] Systeme",
                                  "[07] Journal des operations (audit)", "[08] Retour"])
        kinds = {1: "xray", 2: "access", 3: "nginx", 4: "panel", 5: "bot", 6: "system", 7: "audit"}
        if not idx or idx == 8:
            return
        ok, txt = self.call(core.read_logs, self.actor, kinds.get(idx, "xray"), 60) or (False, "Erreur")
        show("JOURNAL - %s" % kinds.get(idx, ""), str(txt).splitlines()[-45:] or ["(vide)"])
        pause()

    def backup_menu(self):
        while True:
            ok, items = backup_core.list_backups(self.actor)
            lines = ["%s | %s | %s%s" % (b["name"], b["modified"],
                                         "%.1f Ko" % (b["size"] / 1024),
                                         " | chiffree" if b["encrypted"] else "")
                     for b in items] or ["Aucune sauvegarde."]
            idx = choose("SAUVEGARDES & RESTAURATION", lines + [
                "", "[01] Creer une sauvegarde", "[02] Restaurer une sauvegarde", "[03] Retour"])
            start = len(lines)
            sel = (idx - start - 2) if idx else -1
            if sel == 2:
                return
            if sel == 0:
                pw = ask("Phrase secrete de chiffrement (optionnelle)", default="", required=False)
                note = ask("Note", default="", required=False)
                try:
                    okb, info = backup_core.create_backup(self.actor, passphrase=pw or None, note=note)
                    show("SAUVEGARDE", ["Archive : %s" % info["name"],
                                        "Taille : %.1f Ko" % (info["size"] / 1024),
                                        "Chiffree : %s" % ("oui" if info["encrypted"] else "non")], color=GR)
                except Exception as exc:
                    show("ECHEC", [str(exc)], color=RD)
                pause()
            elif sel == 1 and items:
                name = ask("Nom de l'archive", default=items[0]["name"])
                if not ask_yes("Restaurer %s ? Une sauvegarde prealable sera creee." % name):
                    continue
                pw = ask("Phrase secrete si archive chiffree (optionnel)", default="", required=False)
                path = os.path.join(store.BACKUP_DIR, os.path.basename(name))
                okr, rep = backup_core.restore_backup(self.actor, path, passphrase=pw or None)
                if okr:
                    lines = ["Restauration terminee.",
                             "Comptes : %s" % (rep.get("counts") or {}),
                             "Sauvegarde prealable : %s" % rep.get("backup_before_restore")]
                    for w in rep.get("warnings") or []:
                        lines.append("Attention : %s" % w)
                    for a in rep.get("adapted_configs") or []:
                        lines.append("Adapte : %s -> %s" % (a["config"], a["action"]))
                    show("RESTAURATION", lines, color=GR)
                else:
                    show("ECHEC RESTAURATION", [str(rep)], color=RD)
                pause()

    def domain_menu(self):
        current = store.get_setting("domain", "")
        show("DOMAINE", ["Domaine actuel : %s" % (current or "(non defini)"),
                         "Le domaine est utilise par nginx (certificat TLS), le panel et les liens clients."])
        new = ask("Nouveau domaine (vide = inchange)", default="", required=False)
        if new:
            ok, res = self.call(core.set_domain, self.actor, new) or (False, "Erreur")
            show("DOMAINE", [str(res)], color=GR if ok else RD)
            pause()

    def run(self):
        while True:
            try:
                self.main_menu()
                return
            except (KeyboardInterrupt, ConsoleExit):
                return


def render_selfcheck():
    """Verifie l'alignement des cadres (courts, longs, erreurs) sans terminal."""
    problems = []
    for width in (42, 60, 78):
        for title, lines in (("TEST", ["court"]),
                             ("TITRE TRES LONG " * 4,
                              ["ligne tres longue sans espaces " * 6,
                               " erreur: conflit de port 443/tcp avec nginx", ""])):
            box = box_lines(title, lines, width=width)
            lens = {visible_len(strip_ansi(l)) for l in box}
            if len(lens) != 1:
                problems.append("largeur irreguliere %s (width=%d): %s" % (lens, width, title))
            for l in box:
                if visible_len(strip_ansi(l)) != width:
                    problems.append("ligne de largeur %d au lieu de %d" % (
                        visible_len(strip_ansi(l)), width))
    return problems


def main():
    args = sys.argv[1:]
    if "--check" in args:
        problems = render_selfcheck()
        if problems:
            for p in problems:
                print("ECHEC:", p)
            sys.exit(1)
        print("OK: cadres alignes (UTF-8 et ASCII, court/long/erreur)")
        return
    con = Console()
    try:
        if "--protocol" in args:
            proto = args[args.index("--protocol") + 1]
            con.protocol_menu(proto)
            return
        if "--section" in args:
            sec = args[args.index("--section") + 1]
            fn = {"ports": con.ports_menu, "configs": con.configs_menu,
                  "users": con.users_menu, "backup": con.backup_menu,
                  "domain": con.domain_menu, "services": con.services_menu,
                  "logs": con.logs_menu, "panel": con.panel_menu,
                  "accounts": con.all_accounts_menu}.get(sec)
            if fn:
                fn()
            return
        con.run()
    except (KeyboardInterrupt, ConsoleExit):
        return


if __name__ == "__main__":
    main()
