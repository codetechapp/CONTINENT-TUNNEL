#!/usr/bin/env python3
"""CONTINENT TUNNEL - Console terminal (proprietaire du VPS).

Interface unique du terminal : nettoyage a chaque transition, cadres alignes
selon la largeur reelle, repli ASCII, selections 1/01, categories claires.
Toutes les actions passent par le backend commun (continent_core), comme le
panel web et le bot Telegram.
"""
import os
import shutil
import subprocess
import sys
import unicodedata

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(BASE_DIR, "modules"), os.path.join(BASE_DIR, "lib"),
           os.path.join(BASE_DIR, "module"),
           os.path.join(os.path.dirname(BASE_DIR), "module"),
           "/opt/continent/lib", os.environ.get("CONTINENT_LIB", "")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import backup_core  # noqa: E402
import configs_core  # noqa: E402
import continent_core as core  # noqa: E402
import license_core  # noqa: E402
import ports_core  # noqa: E402
import store  # noqa: E402
import update_core  # noqa: E402
import xray_conf  # noqa: E402

FOOTER = "CONTINENT TUNNEL"


# ---------------------------------------------------------------------------
# Affichage : largeur reelle, cadres, couleurs, nettoyage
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


def _fold(text):
    """Repli ASCII (accents retires) quand Unicode n'est pas disponible."""
    if use_unicode():
        return str(text)
    norm = unicodedata.normalize("NFKD", str(text))
    return norm.encode("ascii", "ignore").decode("ascii")


def strip_ansi(text):
    out = []
    i = 0
    text = str(text)
    while i < len(text):
        if text[i] == "\033":
            j = text.find("m", i)
            i = (j + 1) if j != -1 else len(text)
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def display_width(text):
    """Largeur reelle a l'ecran (ANSI, caracteres combinants et larges)."""
    width = 0
    for ch in strip_ansi(text):
        if unicodedata.combining(ch) or ch in ("\ufe0e", "\ufe0f", "\u200d"):
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def visible_len(text):
    return display_width(text)


def truncate_display(text, width):
    text = str(text)
    if display_width(text) <= width:
        return text
    if width <= 1:
        return ""
    out = []
    used = 0
    for ch in text:
        w = 0 if (unicodedata.combining(ch) or ch in ("\ufe0e", "\ufe0f")) else \
            (2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1)
        if used + w > width - 1:
            break
        out.append(ch)
        used += w
    return "".join(out) + "."


def wrap_line(text, width):
    """Decoupe un texte en lignes dont la largeur reelle ne depasse pas width."""
    text = str(text).replace("\t", "    ")
    if not text:
        return [""]
    width = max(1, int(width))
    out = []
    for raw in text.split("\n"):
        if display_width(raw) <= width:
            out.append(raw)
            continue
        line = ""
        for ch in raw:
            if display_width(line) + display_width(ch) > width:
                out.append(line)
                line = ch
            else:
                line += ch
        if line or not out:
            out.append(line)
    return out or [""]


def box_lines(title, lines, width=None, color=None):
    """Construit un cadre parfaitement aligne (haut, contenu, bas : meme largeur)."""
    g = _g()
    width = max(20, int(width or term_width()))
    inner = width - 4
    color = color if color is not None else LN
    top_label = _fold(" %s " % str(title).strip()) if str(title).strip() else ""
    top_label = truncate_display(top_label, inner)
    fill = max(0, width - 2 - display_width(top_label))
    left = fill // 2
    top = g["tl"] + g["h"] * left + top_label + g["h"] * (fill - left) + g["tr"]
    out = [_paint(color, top)]
    for raw in lines:
        for piece in wrap_line(_fold(raw), inner):
            pad = max(0, inner - display_width(piece))
            out.append(_paint(color, g["v"]) + " " + piece + " " * pad + " "
                       + _paint(color, g["v"]))
    out.append(_paint(color, g["bl"] + g["h"] * (width - 2) + g["br"]))
    return out


def rule_line(text, width=None):
    g = _g()
    width = max(20, int(width or term_width()))
    label = _fold(" %s " % str(text).strip()) if str(text).strip() else ""
    label = truncate_display(label, max(0, width - 4))
    rest = max(0, width - 2 - display_width(label))
    line = g["ml"] + g["h"] * (rest // 2) + label + g["h"] * (rest - rest // 2) + g["mr"]
    return _paint(LN, line)


def clear_screen():
    """Equivalent de la commande `clear` (efface ecran + scrollback) sur TTY."""
    if os.environ.get("CONTINENT_NO_CLEAR") == "1":
        return
    if getattr(sys.stdout, "isatty", lambda: False)():
        sys.stdout.write("\033[2J\033[H\033[3J")
        sys.stdout.flush()


def show(title, lines, footer_text=FOOTER, clear=True, color=None):
    if clear:
        clear_screen()
    for line in box_lines(title, lines, color=color):
        print(line)
    if footer_text:
        print(rule_line(footer_text))


def error_box(msg):
    show("ERREUR", [str(msg)], color=RD)
    pause()


class ConsoleExit(Exception):
    """Fin de l'entree standard (EOF) ou interruption clavier."""


def _read_line(prompt, secret=False):
    try:
        if secret and getattr(sys.stdin, "isatty", lambda: False)():
            import getpass
            return getpass.getpass(prompt)
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        raise ConsoleExit()


def pause(msg="Appuyez sur Entree pour continuer..."):
    try:
        input("\n" + msg)
    except (EOFError, KeyboardInterrupt):
        raise ConsoleExit()


def ask(label, default=None, required=True, secret=False, validator=None):
    suffix = " [%s]" % default if (default not in (None, "") and not secret) else ""
    while True:
        raw = _read_line("  %s%s : " % (label, suffix), secret=secret).strip()
        val = raw if raw != "" else (str(default) if default is not None else "")
        if not val:
            if required:
                print("  " + _paint(RD, "Valeur requise."))
                continue
            return ""
        if validator:
            err = validator(val)
            if err:
                print("  " + _paint(RD, str(err)))
                continue
        return val


def ask_int(label, default=None, minimum=None, maximum=None):
    def _v(raw):
        try:
            val = int(raw)
        except (TypeError, ValueError):
            return "Nombre entier attendu."
        if minimum is not None and val < minimum:
            return "Minimum : %d" % minimum
        if maximum is not None and val > maximum:
            return "Maximum : %d" % maximum
        return None
    while True:
        raw = ask(label, default, validator=_v)
        return int(raw)


def ask_yes(label, default=False):
    while True:
        raw = _read_line("  %s (oui/non) : " % label).strip().lower()
        if raw == "":
            return default
        if raw in ("o", "oui", "y", "yes"):
            return True
        if raw in ("n", "non", "no"):
            return False
        print("  " + _paint(RD, "Repondez oui ou non."))


def ask_date(label, default="", required=False):
    import datetime as _dt

    def _v(raw):
        try:
            _dt.datetime.strptime(raw[:10], "%Y-%m-%d")
            return None
        except ValueError:
            return "Date invalide (format AAAA-MM-JJ)."
    return ask(label, default or None, required=required, validator=_v)


def menu(title, extra_lines=None, options=None, footer=FOOTER, allow_back=True,
         color=None, prompt="Votre choix", allow_quit=False):
    """Menu numerote robuste : 1/01 acceptes, saisie invalide expliquee.

    Retourne l'index (0..N-1) de l'option choisie, ou None pour Retour/Annuler.
    """
    extra = list(extra_lines or [])
    opts = list(options or [])
    base = extra + ([""] if extra else [])
    numbered = ["[%02d] %s" % (i + 1, o) for i, o in enumerate(opts)]
    errors = 0
    err_msg = ""
    while True:
        lines = base + numbered
        if err_msg:
            lines = lines + ["", err_msg]
        show(title, lines, footer_text=footer, color=color)
        hint = " (0 = retour)" if allow_back else ""
        raw = _read_line("  %s%s : " % (prompt, hint)).strip()
        low = raw.lower()
        if allow_back and (raw == "" or low in ("0", "r", "retour", "b", "back")):
            return None
        if allow_quit and low in ("q", "quit", "quitter", "exit"):
            return None
        if raw.isdigit():
            n = int(raw)
            if 1 <= n <= len(opts):
                return n - 1
        errors += 1
        err_msg = _paint(RD, "Choix invalide : %s (attendu 1-%d)." % (raw or "(vide)", len(opts)))
        if errors >= 3:
            show(title, base + numbered + ["", "Trop de saisies invalides : retour."],
                 footer_text=footer, color=RD)
            pause()
            return None


def _pick_from(title, options, extra=None, allow_back=True):
    idx = menu(title, extra, options, allow_back=allow_back)
    return idx


# ---------------------------------------------------------------------------
# Console
# ---------------------------------------------------------------------------

class Console:
    def __init__(self):
        store.init_db()
        try:
            core.sync_domain_setting()
        except Exception:
            pass
        self.actor = {"username": os.environ.get("CONTINENT_ACTOR", "root"),
                      "role": "owner", "status": "active"}
        self.license = None

    # ---- outils ----
    def call(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PermissionError as exc:
            error_box("Acces refuse: %s" % exc)
            return None
        except ConsoleExit:
            raise
        except Exception as exc:
            error_box("Erreur: %s" % exc)
            return None

    def delegate(self, script, args=None, confirm=None, pause_after=True):
        if not os.path.exists(script):
            error_box("Commande introuvable: %s" % script)
            return
        if confirm and not ask_yes(confirm):
            return
        subprocess.run(["bash", script] + list(args or []))
        if pause_after:
            pause()

    def _cached_ip(self):
        try:
            st = license_core.load_state()
            ip = st.get("public_ip")
            if ip:
                return ip
        except Exception:
            pass
        try:
            with open(os.path.join(store.DATA_DIR, "public_ip"), "r", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""

    def header(self):
        domain = store.get_setting("domain", "") or "(non defini)"
        st = store.query_one("SELECT COUNT(*) AS n FROM clients WHERE status='active'")["n"]
        cfgs = store.query_one("SELECT COUNT(*) AS n FROM configs")["n"]
        lines = [
            "Domaine : %s" % domain,
            "IP publique : %s   |   Version : %s" % (self._cached_ip() or "-",
                                                    update_core.installed_version()),
            "Comptes actifs : %s   |   Configurations : %s" % (st, cfgs),
            "Session : proprietaire du VPS (%s)" % self.actor["username"],
        ]
        if self.license:
            lines.append("Licence : %s - %s" % (self.license.get("status", "?"),
                                               self.license.get("expires") or "-"))
        return lines

    # ---- licence ----
    def license_gate(self):
        if os.environ.get("CONTINENT_LICENSE_TEST_BYPASS") == "1":
            self.license = {"valid": True, "status": "valid", "expires": "test",
                            "message": "Mode test"}
            return True, self.license
        try:
            res = license_core.cached_status()
        except Exception as exc:
            res = {"valid": False, "status": "unverified", "message": str(exc)}
        self.license = res
        return bool(res.get("valid")), res

    def license_screen(self, res):
        while True:
            idx = menu("LICENCE CONTINENT TUNNEL",
                       license_core.status_summary(res),
                       ["Verifier maintenant (source centrale)",
                        "Afficher l'historique des validations", "Quitter"],
                       allow_back=False)
            if idx is None or idx == 2:
                return False
            if idx == 0:
                new = license_core.check(force_remote=True)
                if new.get("valid"):
                    self.license = new
                    return True
                if new.get("uninstall_due"):
                    done, msg = license_core.maybe_auto_uninstall(new)
                    show("LICENCE EXPIREE", [msg], color=RD)
                    pause()
                    if done:
                        return False
                res = new
                show("LICENCE", license_core.status_summary(new), color=RD if not new.get("valid") else GR)
                pause()
            elif idx == 1:
                hist = (license_core.load_state().get("history") or [])[-12:]
                lines = ["%s | %s | %s | %s" % (h.get("ts"), h.get("status"),
                                               h.get("source"), h.get("ip"))
                         for h in hist] or ["Aucun historique."]
                show("HISTORIQUE DES VALIDATIONS", lines)
                pause()

    # ---- menu principal ----
    def run(self):
        """Point d'entree : ecran licence bloquant si besoin, puis menu principal."""
        ok, res = self.license_gate()
        if not ok and not self.license_screen(res):
            return
        self.main_menu()

    def main_menu(self):
        while True:
            ok, res = self.license_gate()
            if not ok:
                if not self.license_screen(res):
                    return
                continue
            idx = menu("CONTINENT TUNNEL - MENU PRINCIPAL", self.header(),
                       ["CATEGORIE 1 - VPN & PROXY PROTOCOLS",
                        "CATEGORIE 2 - TOOLS & CONFIGURATION",
                        "CATEGORIE 3 - MANAGEMENT",
                        "Quitter"],
                       footer=self.footer_main(), allow_back=False)
            if idx is None or idx == 3:
                return
            if idx == 0:
                self.protocols_category()
            elif idx == 1:
                self.tools_category()
            elif idx == 2:
                self.management_category()

    def footer_main(self):
        if use_unicode():
            return "🜲 PPS TECH 🜲 - Auto Script By Continent Team"
        return "PPS TECH - Auto Script By Continent Team"

    def protocols_category(self):
        protos = ["ssh", "vless", "vmess", "trojan", "shadowsocks", "socks", "http",
                  "wireguard", "hysteria", "masque", "zivpn", "udp", "tunnel"]
        labels = ["SSH / WebSocket", "VLESS", "VMess", "Trojan", "Shadowsocks", "SOCKS",
                  "HTTP Proxy", "WireGuard", "Hysteria 2", "MASQUE", "ZIVPN", "UDP Custom",
                  "Tunnel (configuration seulement)"]
        while True:
            idx = menu("CATEGORIE 1 - VPN & PROXY PROTOCOLS",
                       ["Choisissez un protocole pour gerer ses comptes."], labels)
            if idx is None:
                return
            self.protocol_menu(protos[idx])

    def tools_category(self):
        items = [
            ("Configurations (Xray)", self.configs_menu),
            ("Ports", self.ports_menu),
            ("Pare-feu", self.firewall_menu),
            ("Gestion des PATH", self.paths_menu),
            ("Domaine", self.domain_menu),
            ("Certificats TLS", self.certs_menu),
            ("Noeuds de connexion", self.nodes_menu),
            ("Services", self.services_menu),
            ("Journaux", self.logs_menu),
            ("Utilisateurs, roles & quotas", self.users_menu),
            ("Quotas", self.quotas_menu),
            ("Sauvegardes", self.backup_menu),
            ("Restauration", self.restore_menu),
            ("Mises a jour", self.update_menu),
            ("Rollback", self.rollback_menu),
        ]
        while True:
            idx = menu("CATEGORIE 2 - TOOLS & CONFIGURATION",
                       ["Outils d'administration du serveur et des configurations."],
                       [label for label, _fn in items])
            if idx is None:
                return
            items[idx][1]()

    def management_category(self):
        items = [
            ("Panel web", self.panel_menu),
            ("Bot Telegram", self.bot_menu),
            ("Gestion des comptes", self.accounts_center),
            ("Gestion des revendeurs", self.resellers_menu),
            ("Statistiques", self.statistics_menu),
            ("Informations systeme", self.system_info_menu),
            ("Securite", self.security_menu),
            ("Installation", self.installation_menu),
            ("Desinstallation", self.uninstall_menu),
            ("Licence", self.license_menu),
        ]
        while True:
            idx = menu("CATEGORIE 3 - MANAGEMENT",
                       ["Gestion des interfaces, des roles et du serveur."],
                       [label for label, _fn in items])
            if idx is None:
                return
            items[idx][1]()

    def license_menu(self):
        while True:
            res = license_core.cached_status()
            idx = menu("LICENCE", license_core.status_summary(res),
                       ["Verifier maintenant (source centrale)", "Actualiser l'affichage"])
            if idx is None:
                return
            if idx == 0:
                new = license_core.check(force_remote=True)
                if new.get("uninstall_due"):
                    done, msg = license_core.maybe_auto_uninstall(new)
                    show("LICENCE EXPIREE", [msg], color=RD)
                    pause()
                    if done:
                        return
                show("LICENCE", license_core.status_summary(new),
                     color=GR if new.get("valid") else RD)
                pause()

    def uninstall_menu(self):
        show("DESINSTALLATION", [
            "Supprime les services, commandes et fichiers CONTINENT TUNNEL.",
            "Les fichiers personnels /root/*.sh et les paquets ne sont pas touches.",
            "Les sauvegardes sont conservees dans /var/backups/continent.",
        ], color=YL)
        if not ask_yes("Confirmer la desinstallation de CONTINENT TUNNEL ?"):
            pause()
            return
        self.delegate("/usr/local/sbin/uninstall")

    # ---- protocoles et comptes ----
    def _protocol_info_lines(self, proto):
        lines = []
        if proto in store.XRAY_PROTOS:
            cfgs = store.query("SELECT * FROM configs WHERE protocol=? AND enabled=1 ORDER BY id", (proto,))
            for c in cfgs:
                cc = configs_core.get_config(c["id"])
                cnt = store.query_one("SELECT COUNT(*) AS n FROM clients WHERE config_id=?",
                                      (c["id"],))["n"]
                lines.append("Config %s : %s/%s - %s - %d compte(s)" % (
                    c["name"], c["transport"], c["security"],
                    configs_core.describe_applied(cc), cnt))
            if not cfgs:
                lines.append("Aucune configuration active pour ce protocole.")
        elif proto == "ssh":
            lines.append("OpenSSH 22/tcp, Dropbear %s, WS 80/443, Stunnel 447/777/442" %
                         ",".join(map(str, ports_core.dropbear_ports())))
        elif proto == "zivpn":
            lines.append("ZIVPN UDP 5667 (comptes dans /etc/zivpn/user.txt)")
        elif proto == "udp":
            lines.append("UDP Custom 36712 (identifiants SSH partages)")
        elif proto == "tunnel":
            lines.append("Protocole tunnel : configuration Xray sans compte client.")
        return lines

    def protocol_menu(self, proto):
        while True:
            extra = self._protocol_info_lines(proto)
            if proto in store.XRAY_CONFIG_ONLY:
                opts = ["Voir les configurations", "Explication du protocole"]
            else:
                opts = ["Creer un compte", "Lister les comptes", "Rechercher un compte",
                        "Detail d'un compte", "Renouveler un compte", "Suspendre un compte",
                        "Reactiver un compte", "Supprimer un compte", "Quota trafic d'un compte"]
                if proto in store.SYS_PROTOS:
                    opts.append("Changer le mot de passe d'un compte")
            idx = menu("PROTOCOLE %s" % proto.upper(), extra, opts)
            if idx is None:
                return
            action = opts[idx]
            if action == "Voir les configurations":
                self.configs_menu()
                continue
            if action == "Explication du protocole":
                show("PROTOCOLE TUNNEL", [
                    "Le protocole tunnel reecrit le trafic vers une cible (configuration Xray).",
                    "Il n'a pas de comptes clients : gerez-le dans Outils > Configurations."])
                pause()
                continue
            self.protocol_action(proto, action)

    def _detail_lines(self, res):
        lines = ["Compte : %s (%s)" % (res.get("username"), str(res.get("proto", "")).upper()),
                 "Configuration : %s" % (res.get("config_name") or "-"),
                 "Expiration : %s (%s j restants)" % (res.get("expiry"), res.get("remaining_days")),
                 "Statut : %s" % res.get("status"),
                 "Connexion : %s" % (res.get("connection") or "-"),
                 "Trafic : %.1f Mo%s" % (
                     (res.get("used_bytes") or 0) / 1048576,
                     (" / %.1f Mo" % (res["quota_bytes"] / 1048576)) if res.get("quota_bytes") else " / illimite")]
        if res.get("note_secret"):
            lines.append(str(res["note_secret"]))
        for k, v in (res.get("links") or {}).items():
            if v in (None, ""):
                continue
            lines.append("%s : %s" % (k, v))
        return lines

    def _show_detail(self, res, title="DETAIL DU COMPTE", extra=None):
        lines = list(extra or []) + self._detail_lines(res)
        show(title, lines)
        pause()

    def _pick_account(self, proto, title):
        res = self.call(core.list_accounts, self.actor, proto=proto)
        if not isinstance(res, tuple):
            return None
        _ok, rows = res
        if not rows:
            show(title, ["Aucun compte %s." % proto.upper()])
            pause()
            return None
        rows = rows[:60]
        opts = ["%s | %s | %s | %s j" % (a["username"], a["expiry"], a["status"],
                                         a["remaining_days"]) for a in rows]
        idx = menu(title, ["Selectionnez un compte (%d)." % len(rows)], opts)
        if idx is None:
            return None
        return rows[idx]

    def _pick_config(self, proto):
        cfgs = store.query("SELECT * FROM configs WHERE protocol=? AND enabled=1 ORDER BY id", (proto,))
        if not cfgs:
            return None
        if len(cfgs) == 1:
            return cfgs[0]["id"]
        opts = ["%s (%s/%s) - %s" % (
            c["name"], c["transport"], c["security"],
            configs_core.describe_applied(configs_core.get_config(c["id"]))) for c in cfgs]
        idx = menu("CHOISIR UNE CONFIGURATION - %s" % proto.upper(), [], opts)
        return cfgs[idx]["id"] if idx is not None else None

    @staticmethod
    def _v_name(raw):
        return None if store.NAME_RE.match(raw or "") else \
            "Nom invalide (2-32 caracteres : lettres, chiffres, _ -)."

    @staticmethod
    def _v_pass(raw):
        if raw == "":
            return None
        return None if store.PW_RE.match(raw) else "Mot de passe invalide (4-64 caracteres ASCII)."

    def _show_result(self, title, res, ok_title=None):
        ok, msg = res if isinstance(res, tuple) else (False, "Erreur")
        show(title, [str(msg)], color=GR if ok else RD)
        pause()
        return ok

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
                    show("CREATION", ["Aucune configuration %s active. Ajoutez-en une dans "
                                      "Outils > Configurations." % proto.upper()])
                    pause()
                    return
            show("CREATION - %s" % proto.upper(), ["Renseignez les informations du compte."])
            username = ask("Nom d'utilisateur", validator=self._v_name)
            password = None
            if proto in store.SYS_PROTOS:
                password = ask("Mot de passe (vide = automatique)", default="", required=False,
                               secret=True, validator=self._v_pass) or None
            days = ask_int("Duree en jours", default="30", minimum=1, maximum=3650)
            quota_mb = ask_int("Quota trafic en Mo (0 = illimite)", default="0", minimum=0)
            note = ask("Note (optionnel)", default="", required=False)
            try:
                res = core.create_account(self.actor, proto, username, days, password=password,
                                          config_id=config_id, quota_bytes=quota_mb * 1048576,
                                          note=note)
            except PermissionError as exc:
                show("ACCES REFUSE", [str(exc)], color=RD)
                pause()
                return
            except Exception as exc:
                show("ECHEC", [str(exc)], color=RD)
                pause()
                return
            ok, data = res if isinstance(res, tuple) else (False, "Erreur")
            if not ok:
                show("ECHEC", [str(data)], color=RD)
                pause()
                return
            lines = [str(data.get("message") or "Compte cree."),
                     "Compte : %s (%s)" % (data.get("username"), proto.upper()),
                     "Expiration : %s" % (data.get("expiry") or "-")]
            if data.get("password"):
                lines.append("Mot de passe : %s" % data["password"])
                lines.append("(affiche une seule fois - non stocke en clair)")
            detail = data.get("detail")
            if not detail:
                cid = data.get("config_id") or config_id
                r2 = self.call(core.account_detail, self.actor, proto, data.get("username"), cid)
                if isinstance(r2, tuple) and r2[0]:
                    detail = r2[1]
            if detail:
                lines += self._detail_lines(detail)[1:]
            show("COMPTE CREE", lines, color=GR)
            pause()
        elif action == "Lister les comptes":
            res = self.call(core.list_accounts, self.actor, proto=proto)
            if not isinstance(res, tuple):
                return
            ok, rows = res
            lines = ["%s | %s | %s | %s j" % (a["username"], a["expiry"], a["status"],
                                              a["remaining_days"]) for a in (rows or [])[:80]]
            show("COMPTES %s" % proto.upper(), lines or ["Aucun compte."])
            pause()
        elif action == "Rechercher un compte":
            term = ask("Recherche", required=True)
            res = self.call(core.list_accounts, self.actor, proto=proto, search=term)
            rows = res[1] if isinstance(res, tuple) else []
            lines = ["%s | %s | %s" % (a["username"], a["expiry"], a["status"])
                     for a in (rows or [])] or ["Aucun resultat."]
            show("RECHERCHE", lines)
            pause()
        elif action == "Detail d'un compte":
            a = self._pick_account(proto, "DETAIL DU COMPTE")
            if not a:
                return
            res = self.call(core.account_detail, self.actor, proto, a["username"], a["config_id"])
            if isinstance(res, tuple):
                if res[0]:
                    self._show_detail(res[1])
                else:
                    show("ERREUR", [str(res[1])], color=RD)
                    pause()
        elif action == "Renouveler un compte":
            a = self._pick_account(proto, "RENOUVELER UN COMPTE")
            if not a:
                return
            days = ask_int("Jours a ajouter", default="30", minimum=1, maximum=3650)
            res = self.call(core.renew_account, self.actor, proto, a["username"], days,
                            a["config_id"]) or (False, "Erreur")
            self._show_result("RENOUVELLEMENT", res)
        elif action == "Suspendre un compte":
            a = self._pick_account(proto, "SUSPENDRE UN COMPTE")
            if not a:
                return
            res = self.call(core.suspend_account, self.actor, proto, a["username"],
                            a["config_id"]) or (False, "Erreur")
            self._show_result("SUSPENSION", res)
        elif action == "Reactiver un compte":
            a = self._pick_account(proto, "REACTIVER UN COMPTE")
            if not a:
                return
            res = self.call(core.resume_account, self.actor, proto, a["username"],
                            a["config_id"]) or (False, "Erreur")
            self._show_result("REACTIVATION", res)
        elif action == "Supprimer un compte":
            a = self._pick_account(proto, "SUPPRIMER UN COMPTE")
            if not a:
                return
            if ask_yes("Supprimer definitivement %s (%s) ?" % (a["username"], proto.upper())):
                res = self.call(core.delete_account, self.actor, proto, a["username"],
                                a["config_id"]) or (False, "Erreur")
                self._show_result("SUPPRESSION", res)
        elif action == "Quota trafic d'un compte":
            a = self._pick_account(proto, "QUOTA TRAFIC")
            if not a:
                return
            mb = ask_int("Quota en Mo (0 = illimite)", default="0", minimum=0)
            res = self.call(core.set_account_quota, self.actor, proto, a["username"],
                            mb * 1048576, a["config_id"]) or (False, "Erreur")
            self._show_result("QUOTA", res)
        elif action == "Changer le mot de passe d'un compte":
            a = self._pick_account(proto, "MOT DE PASSE")
            if not a:
                return
            pw = ask("Nouveau mot de passe", validator=self._v_pass, secret=True)
            res = self.call(core.reset_account_password, self.actor, proto, a["username"],
                            pw, a["config_id"]) or (False, "Erreur")
            self._show_result("MOT DE PASSE", res)

    def account_actions(self, a):
        proto = a["proto"]
        while True:
            extra = ["Compte : %s (%s)" % (a["username"], proto.upper()),
                     "Expiration : %s | Statut : %s | Configuration : %s" %
                     (a["expiry"], a["status"], a.get("config_name") or "-")]
            opts = ["Detail", "Renouveler", "Suspendre", "Reactiver", "Supprimer",
                    "Quota trafic", "Changer le mot de passe"]
            if proto not in store.SYS_PROTOS:
                opts.remove("Changer le mot de passe")
            idx = menu("COMPTE %s" % a["username"], extra, opts)
            if idx is None:
                return
            act = opts[idx]
            if act == "Detail":
                res = self.call(core.account_detail, self.actor, proto, a["username"], a["config_id"])
                if isinstance(res, tuple):
                    if res[0]:
                        self._show_detail(res[1])
                    else:
                        show("ERREUR", [str(res[1])], color=RD)
                        pause()
            elif act == "Renouveler":
                days = ask_int("Jours a ajouter", default="30", minimum=1, maximum=3650)
                self._show_result("RENOUVELLEMENT", self.call(
                    core.renew_account, self.actor, proto, a["username"], days, a["config_id"]))
            elif act == "Suspendre":
                self._show_result("SUSPENSION", self.call(
                    core.suspend_account, self.actor, proto, a["username"], a["config_id"]))
            elif act == "Reactiver":
                self._show_result("REACTIVATION", self.call(
                    core.resume_account, self.actor, proto, a["username"], a["config_id"]))
            elif act == "Supprimer":
                if ask_yes("Supprimer definitivement %s (%s) ?" % (a["username"], proto.upper())):
                    self._show_result("SUPPRESSION", self.call(
                        core.delete_account, self.actor, proto, a["username"], a["config_id"]))
                    return
            elif act == "Quota trafic":
                mb = ask_int("Quota en Mo (0 = illimite)", default="0", minimum=0)
                self._show_result("QUOTA", self.call(
                    core.set_account_quota, self.actor, proto, a["username"],
                    mb * 1048576, a["config_id"]))
            elif act == "Changer le mot de passe":
                pw = ask("Nouveau mot de passe", validator=self._v_pass, secret=True)
                self._show_result("MOT DE PASSE", self.call(
                    core.reset_account_password, self.actor, proto, a["username"], pw, a["config_id"]))

    def accounts_center(self):
        while True:
            term = ask("Filtrer par nom (vide = tous)", default="", required=False)
            res = self.call(core.list_accounts, self.actor, search=term or None)
            if not isinstance(res, tuple):
                return
            _ok, rows = res
            rows = rows or []
            if not rows:
                show("GESTION DES COMPTES", ["Aucun compte trouve."])
                pause()
                return
            opts = ["%s/%s | %s | %s | %s j" % (
                a["proto"], a["username"], a.get("config_name") or "-", a["status"],
                a["remaining_days"]) for a in rows[:80]]
            idx = menu("GESTION DES COMPTES", ["%d compte(s)." % len(rows)], opts)
            if idx is None:
                return
            self.account_actions(rows[idx])

    # ---- configurations, PATH, ports, pare-feu ----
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
                    "Changer un PATH", "Activer / desactiver", "Supprimer une configuration"]
            idx = menu("CONFIGURATIONS XRAY", lines or ["Aucune configuration."], opts)
            if idx is None:
                return
            act = opts[idx]
            if act == "Creer une configuration":
                self.config_create()
                continue
            if not cfgs:
                show("CONFIGURATIONS", ["Aucune configuration."])
                pause()
                continue
            cidx = menu("CHOISIR UNE CONFIGURATION", [],
                        ["%s (%s/%s/%s)" % (c["name"], c["protocol"], c["transport"],
                                            c["security"]) for c in cfgs])
            if cidx is None:
                continue
            cfg = cfgs[cidx]
            if act == "Modifier une configuration":
                self.config_edit(cfg)
            elif act == "Changer un PATH":
                newp = ask("Nouveau PATH (actuel: %s)" % (cfg["path"] or "vide"),
                           default="", required=False)
                res = self.call(core.config_set_path, self.actor, cfg["id"], newp) or (False, "Erreur")
                self._show_result("PATH", res)
            elif act == "Activer / desactiver":
                res = self.call(core.config_toggle, self.actor, cfg["id"],
                                not cfg["enabled"]) or (False, "Erreur")
                self._show_result("CONFIGURATION", res)
            elif act == "Supprimer une configuration":
                if ask_yes("Supprimer %s et ses %d compte(s) du moteur ?" %
                           (cfg["name"], cfg["clients"])):
                    res = self.call(core.config_delete, self.actor, cfg["id"], True) or (False, "Erreur")
                    self._show_result("SUPPRESSION", res)

    def config_create(self):
        data = self._config_fields()
        if not data:
            return
        res = self.call(core.config_save, self.actor, data)
        if isinstance(res, tuple):
            ok, r = res
            msg = r.get("message") if isinstance(r, dict) else r
            show("CONFIGURATION CREEE" if ok else "ECHEC", [str(msg)], color=GR if ok else RD)
            pause()

    def _config_fields(self, cfg=None):
        c = cfg or {}
        proto_names = list(store.XRAY_MATRIX.keys())
        pidx = menu("PROTOCOLE XRAY", [], proto_names)
        if pidx is None:
            return None
        protocol = proto_names[pidx]
        matrix = store.XRAY_MATRIX[protocol]
        transports = list(matrix.keys())
        tidx = menu("TRANSPORT (%s)" % protocol, [], transports)
        if tidx is None:
            return None
        transport = transports[tidx]
        secs = list(matrix[transport])
        sidx = menu("SECURITE (%s + %s)" % (protocol, transport), [], secs)
        if sidx is None:
            return None
        security = secs[sidx]
        show("CONFIGURATION - %s / %s / %s" % (protocol, transport, security),
             ["Renseignez les parametres de la configuration."])
        name = ask("Nom de la configuration", default=c.get("name") or "%s-%s" % (protocol, transport))
        listen = ask("Adresse d'ecoute", default=c.get("listen") or "127.0.0.1")
        port = ask_int("Port Xray local", default=str(c.get("port") or 2080 + len(store.query("SELECT id FROM configs"))),
                       minimum=1, maximum=65535)
        ex_idx = menu("EXPOSITION", [], ["Partage nginx (443/80 par PATH)", "Directe (port Xray)"])
        if ex_idx is None:
            return None
        expose = "nginx" if ex_idx == 0 else "direct"
        public_port = 443
        if expose == "nginx":
            pp = menu("PORT PUBLIC", [], ["443 (HTTPS)", "80 (HTTP)"])
            public_port = 80 if pp == 1 else 443
        path = ""
        if transport in ("websocket", "httpupgrade", "xhttp", "grpc", "masque"):
            path = ask("PATH / serviceName",
                       default=c.get("path") or ("/" + name.lower().replace(" ", "-")))
        host = ask("Host HTTP (optionnel)", default=c.get("host") or "", required=False)
        sni = ask("SNI (optionnel)", default=c.get("sni") or "", required=False)
        domain = ask("Domaine (optionnel)", default=c.get("domain") or store.get_setting("domain", ""),
                    required=False)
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

    def config_edit(self, cfg):
        while True:
            extra = [
                "Configuration : %s" % cfg["name"],
                "Protocole : %s | Transport : %s | Securite : %s" %
                (cfg["protocol"], cfg["transport"], cfg["security"]),
                "Ecoute : %s:%s | Exposition : %s | PATH : %s" %
                (cfg["listen"], cfg["port"], cfg["expose"], cfg["path"] or "(vide)"),
            ]
            opts = ["Nom", "Port Xray local", "PATH", "Host", "SNI", "Domaine",
                    "Certificat TLS", "Cle TLS", "Flow XTLS"]
            idx = menu("MODIFIER LA CONFIGURATION", extra, opts)
            if idx is None:
                return
            key_name = opts[idx]
            data = {"id": cfg["id"]}
            if key_name == "Nom":
                data["name"] = ask("Nouveau nom", default=cfg["name"])
            elif key_name == "Port Xray local":
                data["port"] = ask_int("Nouveau port local", default=str(cfg["port"]), minimum=1, maximum=65535)
            elif key_name == "PATH":
                data["path"] = ask("Nouveau PATH", default=cfg["path"] or "", required=False)
            elif key_name == "Host":
                data["host"] = ask("Host", default=cfg["host"] or "", required=False)
            elif key_name == "SNI":
                data["sni"] = ask("SNI", default=cfg["sni"] or "", required=False)
            elif key_name == "Domaine":
                data["domain"] = ask("Domaine", default=cfg["domain"] or "", required=False)
            elif key_name == "Certificat TLS":
                data["cert"] = ask("Certificat", default=cfg["cert"] or store.NGINX_CERT)
            elif key_name == "Cle TLS":
                data["key"] = ask("Cle", default=cfg["key"] or store.NGINX_KEY)
            elif key_name == "Flow XTLS":
                data["flow"] = ask("Flow (vide ou xtls-rprx-vision)", default=cfg["flow"] or "", required=False)
            res = self.call(core.config_save, self.actor, data)
            if isinstance(res, tuple):
                ok, r = res
                show("MODIFICATION" if ok else "ECHEC", [str(r)], color=GR if ok else RD)
                pause()
                fresh = configs_core.get_config(cfg["id"])
                if fresh:
                    cfg = fresh

    def paths_menu(self):
        while True:
            cfgs = configs_core.list_configs()
            lines = ["%s | %s/%s | PATH : %s" % (c["name"], c["protocol"], c["transport"],
                                                 c["path"] or "(vide)") for c in cfgs]
            idx = menu("GESTION DES PATH", lines or ["Aucune configuration."],
                       ["Modifier le PATH d'une configuration"])
            if idx is None:
                return
            if not cfgs:
                pause()
                continue
            cidx = menu("CHOISIR UNE CONFIGURATION", [], [c["name"] for c in cfgs])
            if cidx is None:
                continue
            cfg = cfgs[cidx]
            newp = ask("Nouveau PATH (actuel: %s)" % (cfg["path"] or "vide"),
                       default="", required=False)
            res = self.call(core.config_set_path, self.actor, cfg["id"], newp) or (False, "Erreur")
            self._show_result("PATH", res)

    def ports_menu(self):
        while True:
            res = self.call(core.port_matrix, self.actor)
            if not isinstance(res, tuple):
                return
            ok, pm = res
            lines = ["Service | Port | Proto | Ecoute | En ecoute | Pare-feu"]
            for p in pm["ports"]:
                lines.append("%s | %s | %s | %s | %s | %s" % (
                    p["service"], p["port"], p["proto"], p["listen"],
                    "oui" if p["listening"] else ("non" if pm["listening_check"] else "n/a"),
                    "ouvrir" if p["firewall"] else "local"))
            lines.append("Dropbear : %s (OpenSSH conserve 22/tcp)" %
                         ",".join(map(str, pm["dropbear_ports"])))
            opts = ["Verifier un port (conflits)", "Configurer les ports Dropbear",
                    "Regles de pare-feu calculees", "Appliquer les regles de pare-feu"]
            idx = menu("PORTS & PARE-FEU", lines, opts)
            if idx is None:
                return
            if idx == 0:
                port = ask_int("Port", minimum=1, maximum=65535)
                pidx = menu("PROTOCOLE RESEAU", [], ["tcp", "udp"])
                proto = "udp" if pidx == 1 else "tcp"
                listen = ask("Adresse d'ecoute", default="0.0.0.0")
                r = self.call(core.check_port, self.actor, port, proto, listen)
                if isinstance(r, tuple) and r[0]:
                    info = r[1]
                    if info.get("free"):
                        show("PORT LIBRE", ["%d/%s sur %s est libre." % (port, proto, listen)], color=GR)
                    else:
                        show("CONFLITS", ["%s (%s/%s, %s)%s" % (
                            c["service"], c["port"], c["proto"], c["listen"],
                            " - partage possible via nginx" if c.get("can_share") else "")
                            for c in info["conflicts"]], color=RD)
                    pause()
            elif idx == 1:
                val = ask("Ports Dropbear (virgules)",
                          default=",".join(map(str, pm["dropbear_ports"])))
                res2 = self.call(core.set_dropbear_ports, self.actor, val) or (False, "Erreur")
                self._show_result("DROPBEAR", res2)
            elif idx == 2:
                show("PARE-FEU - REGLES CALCULEES",
                     [r["command"] for r in pm["firewall"]] or ["Aucune regle externe."])
                pause()
            elif idx == 3:
                res2 = self.call(core.firewall_apply, self.actor) or (False, "Erreur")
                self._show_result("PARE-FEU", res2)

    def firewall_menu(self):
        while True:
            res = self.call(core.port_matrix, self.actor)
            pm = res[1] if isinstance(res, tuple) else None
            rules = (pm or {}).get("firewall") or []
            lines = ["%d regle(s) calculee(s) a partir des ports configures." % len(rules)]
            lines += [r["command"] for r in rules[:30]]
            if not store.NO_RESTART and os.name != "nt":
                for svc in ("ufw", "fail2ban"):
                    r = subprocess.run(["systemctl", "is-active", svc], capture_output=True, text=True)
                    lines.append("%s : %s" % (svc, (r.stdout or "").strip() or "inconnu"))
            else:
                lines.append("Pare-feu : mode test (aucune commande systeme).")
            idx = menu("PARE-FEU", lines, ["Appliquer les regles calculees", "Actualiser"])
            if idx is None:
                return
            if idx == 0:
                res2 = self.call(core.firewall_apply, self.actor) or (False, "Erreur")
                self._show_result("PARE-FEU", res2)

    # ---- domaine, certificats, noeuds, services, journaux ----
    def domain_menu(self):
        while True:
            res = self.call(core.domain_status, self.actor)
            info = res[1] if isinstance(res, tuple) else {}
            cert = info.get("cert") or {}
            lines = [
                "Domaine : %s" % (info.get("domain") or "(non defini)"),
                "DNS : %s -> %s" % (", ".join(info.get("dns_ips") or []) or "aucun",
                                     "OK" if info.get("dns_ok") else "a verifier"),
                "IP publique : %s" % (info.get("public_ip") or "inconnue"),
                "Nginx server_name : %s" % (info.get("server_name") or "-"),
                "Nginx -t : %s%s" % ("OK" if info.get("nginx_ok") else "ECHEC",
                                      (" - " + info.get("nginx_error")) if info.get("nginx_error") else ""),
                "Certificat : %s - expire : %s (%s j)" % (
                    "valide" if cert.get("valid") else (cert.get("error") or "absent"),
                    cert.get("not_after") or "-", cert.get("days_left")),
                "Panel : %s" % (info.get("panel_url") or "-"),
            ]
            idx = menu("DOMAINE & PANEL", lines, ["Modifier le domaine", "Actualiser"])
            if idx is None:
                return
            if idx == 0:
                current = info.get("domain") or ""
                new = ask("Nouveau domaine", default=current or None,
                          validator=lambda v: None if core.re_domain(v) else "Domaine invalide.")
                ok, msg = self.call(core.set_domain, self.actor, new) or (False, "Erreur")
                if ok and new != current:
                    show("DOMAINE", [str(msg), "Emission d'un certificat pour %s..." % new])
                    okc, msgc = self.call(core.cert_ensure, self.actor, new) or (False, "Erreur")
                    show("CERTIFICAT", [str(msg), str(msgc)], color=GR if okc else YL)
                    pause()
                else:
                    self._show_result("DOMAINE", (ok, msg))

    def certs_menu(self):
        while True:
            res = self.call(core.cert_status, self.actor)
            info = res[1] if isinstance(res, tuple) else {}
            lines = [
                "Domaine : %s" % (info.get("domain") or "(non defini)"),
                "Certificat : %s" % (info.get("cert") or store.NGINX_CERT),
                "Cle privee : %s (%s)" % (info.get("key") or store.NGINX_KEY,
                                         "presente" if info.get("key_exists") else "absente"),
                "Sujet : %s" % (info.get("subject") or "-"),
                "Emetteur : %s" % (info.get("issuer") or "-"),
                "Valide du %s au %s" % (info.get("not_before") or "-", info.get("not_after") or "-"),
                "Jours restants : %s" % info.get("days_left"),
                "Statut : %s%s" % ("valide" if info.get("valid") else "invalide",
                                    " - correspond au domaine" if info.get("matches_domain") else ""),
            ]
            if info.get("error"):
                lines.append("Erreur : %s" % info["error"])
            idx = menu("CERTIFICATS TLS", lines,
                       ["Emettre / installer le certificat", "Renouveler maintenant", "Actualiser"])
            if idx is None:
                return
            if idx == 0:
                res2 = self.call(core.cert_ensure, self.actor) or (False, "Erreur")
                self._show_result("CERTIFICAT", res2)
            elif idx == 1:
                res2 = self.call(core.cert_renew, self.actor) or (False, "Erreur")
                self._show_result("RENOUVELLEMENT TLS", res2)

    def nodes_menu(self):
        while True:
            res = self.call(core.nodes_info, self.actor)
            info = res[1] if isinstance(res, tuple) else {}
            lines = ["Domaine : %s | IP : %s" % (info.get("domain") or "-",
                                                info.get("public_ip") or "-")]
            for n in info.get("nodes") or []:
                lines.append("%s | %s/%s/%s | %s | ecoute: %s | %d compte(s)" % (
                    n["name"], n["protocol"], n["transport"], n["security"],
                    n["endpoint"], "oui" if n["listening"] else ("non" if info.get("listening_check") else "n/a"),
                    n["clients"]))
            if not (info.get("nodes")):
                lines.append("Aucun noeud configure.")
            idx = menu("NOEUDS DE CONNEXION", lines, ["Actualiser"])
            if idx is None:
                return

    def services_menu(self):
        while True:
            res = self.call(core.system_status, self.actor)
            st = res[1] if isinstance(res, tuple) else None
            if not st:
                return
            lines = ["%s : %s" % (k, v) for k, v in (st.get("services") or {}).items()]
            idx = menu("SERVICES DU SERVEUR", lines,
                       ["Demarrer un service", "Redemarrer un service", "Arreter un service",
                        "Actualiser"])
            if idx is None:
                return
            if idx in (0, 1, 2):
                names = list(core.SRV_KEYS.keys())
                sidx = menu("CHOISIR UN SERVICE", [], ["%s (%s)" % (n, core.SRV_KEYS[n]) for n in names])
                if sidx is None:
                    continue
                op = ("start", "restart", "stop")[idx]
                if op == "stop" and not ask_yes("Arreter le service %s ?" % core.SRV_KEYS[names[sidx]]):
                    pause()
                    continue
                res2 = self.call(core.service_action, self.actor, names[sidx], op) or (False, "Erreur")
                self._show_result("SERVICE", res2)

    def logs_menu(self):
        opts = ["Xray erreurs", "Xray acces", "Nginx", "Panel web", "Bot Telegram",
                "Systeme", "Journal des operations (audit)"]
        kinds = ["xray", "access", "nginx", "panel", "bot", "system", "audit"]
        while True:
            idx = menu("JOURNAUX", [], opts)
            if idx is None:
                return
            res = self.call(core.read_logs, self.actor, kinds[idx], 60)
            txt = res[1] if isinstance(res, tuple) else "Erreur"
            lines = str(txt).splitlines()[-45:] or ["(vide)"]
            show("JOURNAL - %s" % opts[idx].upper(), lines)
            pause()

    # ---- utilisateurs, quotas, revendeurs, statistiques, systeme, securite ----
    @staticmethod
    def _fmt_bytes(n):
        try:
            n = float(n or 0)
        except (TypeError, ValueError):
            return "-"
        for unit in ("o", "Ko", "Mo", "Go", "To"):
            if abs(n) < 1024 or unit == "To":
                return "%.1f %s" % (n, unit)
            n /= 1024.0
        return "-"

    def _pick_user(self, title, roles=None):
        res = self.call(core.list_panel_users, self.actor)
        if not isinstance(res, tuple):
            return None
        users = res[1] or []
        if roles:
            users = [u for u in users if u["role"] in roles]
        if not users:
            show(title, ["Aucun utilisateur correspondant."])
            pause()
            return None
        opts = ["%s | %s | %s | expire: %s" % (u["username"], u["role"], u["status"],
                                               u["expires_at"] or "jamais") for u in users]
        idx = menu(title, [], opts)
        if idx is None:
            return None
        return users[idx]

    def _user_modify(self, uname):
        target = store.get_user(uname)
        if not target:
            error_box("Utilisateur introuvable.")
            return
        fields = ["Nouveau mot de passe", "Role", "Duree max par compte",
                  "Quota jours", "Quota comptes", "Expiration", "Statut"]
        fidx = menu("MODIFIER %s" % uname,
                    ["Role : %s | max/compte : %s j | quota jours : %s | quota comptes : %s" % (
                        target["role"], target["max_days"], target["quota_days"],
                        target["quota_accounts"])], fields)
        if fidx is None:
            return
        f = fields[fidx]
        data = {"username": uname}
        if f == "Nouveau mot de passe":
            data["password"] = ask("Nouveau mot de passe", validator=self._v_pass, secret=True)
        elif f == "Role":
            ridx = menu("ROLE", [], ["Revendeur", "Sous-revendeur", "Administrateur",
                                      "Proprietaire", "Client"])
            if ridx is None:
                return
            data["role"] = ["reseller", "sub_reseller", "admin", "owner", "client"][ridx]
        elif f == "Duree max par compte":
            data["max_days"] = ask_int("Duree max", default=str(target["max_days"]), minimum=0)
        elif f == "Quota jours":
            data["quota_days"] = ask_int("Quota jours", default=str(target["quota_days"]), minimum=0)
        elif f == "Quota comptes":
            data["quota_accounts"] = ask_int("Quota comptes", default=str(target["quota_accounts"]), minimum=0)
        elif f == "Expiration":
            data["expires_at"] = ask_date("Expiration (AAAA-MM-JJ, vide = aucune)",
                                          default=target["expires_at"] or "", required=False) or None
        elif f == "Statut":
            sidx = menu("STATUT", [], ["Actif", "Desactive"])
            if sidx is None:
                return
            data["status"] = "active" if sidx == 0 else "disabled"
        res = self.call(core.admin_update_user, self.actor, uname, data) or (False, "Erreur")
        self._show_result("MODIFICATION", res)

    def users_menu(self):
        while True:
            res = self.call(core.list_panel_users, self.actor)
            if not isinstance(res, tuple):
                return
            users = res[1] or []
            lines = []
            for u in users:
                q = u.get("quota") or {}
                if q.get("unlimited"):
                    qtxt = "illimite"
                else:
                    qtxt = "recu %s / distribue %s / restant %s j ; comptes %s/%s" % (
                        q.get("received_days"), q.get("allocated_days"), q.get("remaining_days"),
                        q.get("accounts_active"), q.get("accounts_limit"))
                lines.append("%s | %s | %s | %s | %s" % (
                    u["username"], u["role"], u["status"], qtxt, u["expires_at"] or "jamais"))
            idx = menu("UTILISATEURS, ROLES & QUOTAS", lines or ["Aucun utilisateur."],
                       ["Ajouter un utilisateur", "Modifier un utilisateur",
                        "Supprimer un utilisateur"])
            if idx is None:
                return
            if idx == 0:
                show("AJOUTER UN UTILISATEUR", ["Renseignez les informations."])
                username = ask("Nom d'utilisateur", validator=self._v_name)
                pw = ask("Mot de passe (4-64 caracteres ASCII)", validator=self._v_pass, secret=True)
                ridx = menu("ROLE", [], ["Revendeur", "Sous-revendeur", "Administrateur",
                                          "Proprietaire", "Client"])
                if ridx is None:
                    continue
                role = ["reseller", "sub_reseller", "admin", "owner", "client"][ridx]
                max_days = ask_int("Duree max par compte (jours)", default="30", minimum=0)
                qd = ask_int("Quota jours (0 = illimite)", default="0", minimum=0)
                qa = ask_int("Quota comptes (0 = illimite)", default="0", minimum=0)
                exp = ask_date("Expiration (AAAA-MM-JJ, optionnel)", required=False)
                res2 = self.call(core.admin_create_user, self.actor, {
                    "username": username, "password": pw, "role": role, "max_days": max_days,
                    "quota_days": qd, "quota_accounts": qa, "expires_at": exp or None
                }) or (False, "Erreur")
                self._show_result("UTILISATEUR", res2)
            elif idx == 1:
                u = self._pick_user("CHOISIR UN UTILISATEUR")
                if u:
                    self._user_modify(u["username"])
            elif idx == 2:
                u = self._pick_user("SUPPRIMER UN UTILISATEUR")
                if u and u["username"] == self.actor["username"]:
                    show("SUPPRESSION", ["Impossible de supprimer son propre compte."], color=RD)
                    pause()
                elif u and ask_yes("Supprimer l'utilisateur %s (%s) ?" % (u["username"], u["role"])):
                    res2 = self.call(core.admin_delete_user, self.actor, u["username"]) or (False, "Erreur")
                    self._show_result("SUPPRESSION", res2)

    def quotas_menu(self):
        while True:
            res = self.call(core.list_panel_users, self.actor)
            if not isinstance(res, tuple):
                return
            users = res[1] or []
            lines = []
            for u in users:
                q = u.get("quota") or {}
                if q.get("unlimited"):
                    lines.append("%s | %s | quota illimite | %s compte(s) actif(s)" % (
                        u["username"], u["role"], q.get("accounts_active")))
                else:
                    lines.append("%s | %s | recu %s j | utilise %s j | restant %s j | comptes %s/%s | max/compte %s j" % (
                        u["username"], u["role"], q.get("received_days"), q.get("allocated_days"),
                        q.get("remaining_days"), q.get("accounts_active"), q.get("accounts_limit"),
                        q.get("max_days")))
            idx = menu("QUOTAS", lines or ["Aucun utilisateur."], ["Modifier le quota d'un utilisateur"])
            if idx is None:
                return
            u = self._pick_user("CHOISIR UN UTILISATEUR")
            if not u:
                continue
            target = store.get_user(u["username"])
            fidx = menu("QUOTA DE %s" % u["username"], [],
                        ["Quota jours", "Quota comptes", "Duree max par compte"])
            if fidx is None:
                continue
            data = {"username": u["username"]}
            if fidx == 0:
                data["quota_days"] = ask_int("Quota jours", default=str(target["quota_days"]), minimum=0)
            elif fidx == 1:
                data["quota_accounts"] = ask_int("Quota comptes", default=str(target["quota_accounts"]), minimum=0)
            else:
                data["max_days"] = ask_int("Duree max par compte", default=str(target["max_days"]), minimum=0)
            res2 = self.call(core.admin_update_user, self.actor, u["username"], data) or (False, "Erreur")
            self._show_result("QUOTA", res2)

    def resellers_menu(self):
        while True:
            res = self.call(core.list_panel_users, self.actor)
            if not isinstance(res, tuple):
                return
            users = [u for u in (res[1] or []) if u["role"] in ("reseller", "sub_reseller")]
            lines = []
            for u in users:
                q = u.get("quota") or {}
                lines.append("%s | %s | parent: %s | recu %s j | restant %s j | comptes %s/%s | %s" % (
                    u["username"], u["role"], u.get("parent") or "-", q.get("received_days"),
                    q.get("remaining_days"), q.get("accounts_active"), q.get("accounts_limit"),
                    u["status"]))
            idx = menu("GESTION DES REVENDEURS", lines or ["Aucun revendeur."],
                       ["Creer un sous-revendeur", "Modifier un revendeur",
                        "Supprimer un revendeur"])
            if idx is None:
                return
            if idx == 0:
                show("CREER UN SOUS-REVENDEUR", ["Le sous-revendeur herite du perimetre du proprietaire."])
                username = ask("Nom d'utilisateur", validator=self._v_name)
                pw = ask("Mot de passe (4-64 caracteres ASCII)", validator=self._v_pass, secret=True)
                max_days = ask_int("Duree max par compte (jours)", default="7", minimum=1)
                qd = ask_int("Quota jours", default="30", minimum=1)
                qa = ask_int("Quota comptes", default="5", minimum=0)
                exp = ask_date("Expiration (AAAA-MM-JJ, optionnel)", required=False)
                res2 = self.call(core.reseller_create_sub, self.actor, {
                    "username": username, "password": pw, "max_days": max_days,
                    "quota_days": qd, "quota_accounts": qa, "expires_at": exp or None
                }) or (False, "Erreur")
                self._show_result("REVENDEUR", res2)
            elif idx == 1:
                u = self._pick_user("CHOISIR UN REVENDEUR", roles=("reseller", "sub_reseller"))
                if u:
                    self._user_modify(u["username"])
            elif idx == 2:
                u = self._pick_user("SUPPRIMER UN REVENDEUR", roles=("reseller", "sub_reseller"))
                if u and ask_yes("Supprimer le revendeur %s ?" % u["username"]):
                    res2 = self.call(core.admin_delete_user, self.actor, u["username"]) or (False, "Erreur")
                    self._show_result("SUPPRESSION", res2)

    def statistics_menu(self):
        while True:
            res = self.call(core.statistics, self.actor)
            st = res[1] if isinstance(res, tuple) else {}
            lines = ["Comptes : %d | utilises : %s | quotas : %s" % (
                st.get("accounts_total", 0), self._fmt_bytes(st.get("traffic_used")),
                self._fmt_bytes(st.get("traffic_quota"))),
                "Statuts : %s" % ", ".join("%s=%s" % (k, v) for k, v in (st.get("statuses") or {}).items()),
                "Configurations : %s (%s actives)" % (st.get("configs"), st.get("configs_enabled")),
                "Utilisateurs Telegram : %s | evenements audit : %s" % (
                    st.get("tg_users"), st.get("audit_events"))]
            for role, n in (st.get("users_by_role") or {}).items():
                lines.append("Utilisateurs %s : %s" % (role, n))
            for proto, d in (st.get("by_proto") or {}).items():
                lines.append("%s : total %s | actifs %s | expires %s | suspendus %s | trafic %s" % (
                    proto, d.get("total"), d.get("active"), d.get("expired"), d.get("suspended"),
                    self._fmt_bytes(d.get("traffic"))))
            idx = menu("STATISTIQUES", lines, ["Actualiser"])
            if idx is None:
                return

    def system_info_menu(self):
        while True:
            res = self.call(core.system_info, self.actor)
            i = res[1] if isinstance(res, tuple) else {}
            lines = [
                "Hote : %s | OS : %s" % (i.get("hostname"), i.get("os")),
                "Kernel : %s | Arch : %s | CPU : %s" % (i.get("kernel"), i.get("arch"), i.get("cpu")),
                "Uptime : %s" % i.get("uptime"),
                "Charge : %s" % (", ".join("%.2f" % x for x in (i.get("load") or [])) or "n/a"),
                "Memoire : %s utilisee / %s" % (
                    self._fmt_bytes((i.get("mem_total") or 0) - (i.get("mem_available") or 0)),
                    self._fmt_bytes(i.get("mem_total"))),
                "Disque : %s libre / %s" % (self._fmt_bytes(i.get("disk_free")),
                                             self._fmt_bytes(i.get("disk_total"))),
                "Domaine : %s | IP publique : %s" % (i.get("domain") or "-", i.get("public_ip") or "-"),
                "Version CONTINENT TUNNEL : %s | Python : %s" % (i.get("version"), i.get("python")),
                "Outils : xray=%s nginx=%s openssl=%s" % (
                    "oui" if i.get("xray_bin") else "non", "oui" if i.get("nginx_bin") else "non",
                    "oui" if i.get("openssl_bin") else "non"),
            ]
            idx = menu("INFORMATIONS SYSTEME", lines, ["Actualiser"])
            if idx is None:
                return

    def security_menu(self):
        while True:
            res = self.call(core.security_status, self.actor)
            checks = (res[1] if isinstance(res, tuple) else {}).get("checks") or []
            lines = ["[%s] %s : %s" % ("OK" if c["status"] == "ok" else "ATTENTION",
                                        c["name"], c["detail"]) for c in checks]
            idx = menu("SECURITE", lines or ["Aucun controle."], ["Actualiser"])
            if idx is None:
                return

    def installation_menu(self):
        while True:
            res = self.call(core.installation_info, self.actor)
            i = res[1] if isinstance(res, tuple) else {}
            lines = [
                "Version installee : %s" % i.get("installed_version"),
                "Xray : %s" % i.get("xray_version"),
                "Python : %s | Domaine : %s" % (i.get("python"), i.get("domain") or "-"),
                "Console : %s" % i.get("console"),
                "Panel : %s" % i.get("panel"),
                "Bot : %s" % i.get("bot"),
                "Depot : %s" % i.get("repo"),
                "Fichiers : %s" % ", ".join("%s=%s" % (os.path.basename(k), "ok" if v else "absent")
                                             for k, v in (i.get("paths") or {}).items()),
            ]
            idx = menu("INSTALLATION", lines,
                       ["Appliquer la configuration (Xray + nginx)", "Verifier l'installation"])
            if idx is None:
                return
            if idx == 0:
                import xray_core
                res2 = self.call(xray_core.apply) or (False, "Erreur")
                self._show_result("APPLICATION", res2)
            elif idx == 1:
                lines2 = []
                for k, v in (i.get("paths") or {}).items():
                    lines2.append("%s : %s" % (k, "present" if v else "ABSENT"))
                res_st = self.call(core.system_status, self.actor)
                st = res_st[1] if isinstance(res_st, tuple) else {}
                for k, v in (st.get("services") or {}).items():
                    lines2.append("Service %s : %s" % (k, v))
                lic = license_core.cached_status()
                lines2.append("Licence : %s" % lic.get("status"))
                cinfo = (self.call(core.cert_status, self.actor) or (False, {}))[1]
                if isinstance(cinfo, dict):
                    lines2.append("Certificat : %s" % ("valide" if cinfo.get("valid") else "invalide"))
                show("VERIFICATION DE L'INSTALLATION", lines2)
                pause()

    # ---- sauvegardes, restauration, mises a jour, rollback, panel, bot ----
    def _backup_lines(self, items):
        return ["%s | %s | %.1f Ko%s" % (b["name"], b["modified"], b["size"] / 1024,
                                          " | chiffree" if b["encrypted"] else "")
                for b in (items or [])] or ["Aucune sauvegarde."]

    def backup_menu(self):
        while True:
            res = self.call(backup_core.list_backups, self.actor)
            items = res[1] if isinstance(res, tuple) else []
            idx = menu("SAUVEGARDES", self._backup_lines(items),
                       ["Creer une sauvegarde", "Restaurer une sauvegarde"])
            if idx is None:
                return
            if idx == 0:
                pw = ask("Phrase secrete de chiffrement (optionnelle)", default="",
                         required=False, secret=True)
                note = ask("Note", default="", required=False)
                try:
                    okb, info = backup_core.create_backup(self.actor, passphrase=pw or None, note=note)
                except Exception as exc:
                    show("ECHEC", [str(exc)], color=RD)
                    pause()
                    continue
                if okb:
                    show("SAUVEGARDE CREEE", [
                        "Archive : %s" % info["name"],
                        "Taille : %.1f Ko" % (info["size"] / 1024),
                        "Chiffree : %s" % ("oui" if info["encrypted"] else "non"),
                        "Empreinte SHA-256 : %s" % (info.get("sha256") or "-")], color=GR)
                else:
                    show("ECHEC", [str(info)], color=RD)
                pause()
            elif idx == 1:
                self.restore_menu()

    def restore_menu(self):
        while True:
            res = self.call(backup_core.list_backups, self.actor)
            items = res[1] if isinstance(res, tuple) else []
            if not items:
                show("RESTAURATION", ["Aucune sauvegarde disponible."])
                pause()
                return
            idx = menu("RESTAURATION", self._backup_lines(items), [b["name"] for b in items])
            if idx is None:
                return
            b = items[idx]
            if not ask_yes("Restaurer %s ? Une sauvegarde prealable sera creee." % b["name"]):
                pause()
                continue
            pw = ask("Phrase secrete si archive chiffree (optionnel)", default="",
                     required=False, secret=True)
            path = os.path.join(store.BACKUP_DIR, os.path.basename(b["name"]))
            try:
                okr, rep = backup_core.restore_backup(self.actor, path, passphrase=pw or None)
            except Exception as exc:
                okr, rep = False, str(exc)
            if okr:
                lines = ["Restauration terminee.",
                         "Comptes : %s" % (rep.get("counts") or {}),
                         "Sauvegarde prealable : %s" % rep.get("backup_before_restore")]
                for w in rep.get("warnings") or []:
                    lines.append("Attention : %s" % w)
                for a in rep.get("adapted_configs") or []:
                    lines.append("Adapte : %s -> %s" % (a.get("config"), a.get("action")))
                show("RESTAURATION", lines, color=GR)
            else:
                show("ECHEC RESTAURATION", [str(rep)], color=RD)
            pause()

    def update_menu(self):
        while True:
            st = update_core.status(fetch=True)
            lines = [
                "Version installee : %s" % st["installed"],
                "Version disponible : %s" % (st["available"] if not st.get("error") else "inconnue"),
                "Version minimale autorisee : %s" % st["minimum_version"],
                "Mise a jour obligatoire : %s" % ("oui" if st.get("mandatory") else "non"),
                "Mise a jour requise : %s" % ("oui" if st.get("update_required") else "non"),
                "Canal : %s | publiee : %s" % (st["channel"], st["released"] or "-"),
            ]
            if st.get("notes"):
                lines.append("Notes : %s" % st["notes"])
            if st.get("error"):
                lines.append("Erreur : %s" % st["error"])
            elif not st.get("update_available"):
                lines.append("Le serveur est a jour.")
            last = update_core.load_last_state().get("last_run")
            if last:
                lines.append("Derniere mise a jour : %s - %s" % (last.get("finished_at"), last.get("message")))
            idx = menu("MISES A JOUR", lines, ["Verifier maintenant", "Appliquer la mise a jour"])
            if idx is None:
                return
            if idx == 1:
                if not st.get("update_available"):
                    show("MISE A JOUR", ["Aucune mise a jour disponible."])
                    pause()
                    continue
                if ask_yes("Appliquer la mise a jour %s ?" % st["available"]):
                    self.delegate("/usr/local/sbin/update")

    def rollback_menu(self):
        while True:
            latest = ""
            try:
                names = sorted(os.listdir(store.BACKUP_DIR), reverse=True)
                codes = [n for n in names if n.startswith("update-code-") and n.endswith(".tar.gz")]
                latest = codes[0] if codes else ""
            except OSError:
                pass
            lines = ["Dernier code sauvegarde : %s" % (latest or "aucun"),
                     "Le rollback restaure le code d'avant la derniere mise a jour ou une sauvegarde."]
            idx = menu("ROLLBACK", lines, ["Lancer le rollback (code ou sauvegarde complete)"])
            if idx is None:
                return
            if ask_yes("Le rollback remplace du code ou des donnees. Continuer ?"):
                self.delegate("/usr/local/sbin/rollback")

    def panel_menu(self):
        while True:
            res = self.call(core.panel_info, self.actor)
            if not isinstance(res, tuple) or not res[0]:
                return
            info = res[1]
            lines = ["URL : %s" % info["url"],
                     "Ecoute locale : %s" % info["listen"],
                     "Service : %s" % info.get("service"),
                     "Certificat TLS : %s (expire %s)" % (
                         "valide" if info.get("https_valid") else "invalide/absent",
                         info.get("cert_expires") or "-"),
                     "Fichier identifiants : %s" % (info.get("credentials_file") or "non genere")]
            creds_file = info.get("credentials_file")
            if creds_file and os.path.exists(creds_file):
                try:
                    with open(creds_file, "r", encoding="utf-8") as f:
                        for l in f.read().splitlines():
                            if l.strip():
                                lines.append(l.strip())
                except OSError:
                    pass
            lines.append("Identifiants reserves au proprietaire (jamais affiches aux autres roles ni au bot).")
            idx = menu("PANEL WEB", lines,
                       ["Ouvrir le panel (navigateur si disponible)",
                        "Reinitialiser le mot de passe proprietaire", "Actualiser"])
            if idx is None:
                return
            if idx == 0:
                import shutil
                url = info["url"]
                opened = False
                if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
                    for cmd in ("xdg-open", "sensible-browser"):
                        if shutil.which(cmd):
                            subprocess.Popen([cmd, url], stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL)
                            opened = True
                            break
                show("PANEL WEB", [url, "Ouvert dans le navigateur." if opened else
                                   "Aucun navigateur graphique : ouvrez cette adresse manuellement."])
                pause()
            elif idx == 1:
                if ask_yes("Reinitialiser le mot de passe du proprietaire %s ?" % self.actor["username"]):
                    res2 = self.call(core.panel_reset_password, self.actor, None, self.actor["username"])
                    if isinstance(res2, tuple) and res2[0]:
                        d = res2[1]
                        show("MOT DE PASSE REINITIALISE", [
                            "Utilisateur : %s" % d["username"],
                            "Nouveau mot de passe : %s" % d["password"],
                            "(affiche une seule fois - fichier %s en mode 600)" % d["credentials_file"]],
                            color=GR)
                        pause()
                    elif isinstance(res2, tuple):
                        show("ECHEC", [str(res2[1])], color=RD)
                        pause()

    def bot_menu(self):
        while True:
            res = self.call(core.bot_config_status, self.actor)
            info = res[1] if isinstance(res, tuple) else {}
            lines = ["Configuration : %s" % ("configuree" if info.get("configured") else "non configuree"),
                     "Fichier : %s" % info.get("config_path"),
                     "Super admin : %s" % (info.get("super_admin") or "-"),
                     "Token : %s" % ("configure (non affiche)" if info.get("token_present") else "absent"),
                     "Service continentbot : %s" % info.get("service")]
            idx = menu("BOT TELEGRAM", lines,
                       ["Configurer / installer le bot (continent_bot_panel)",
                        "Demarrer le service", "Redemarrer le service", "Arreter le service",
                        "Journaux du bot", "Actualiser"])
            if idx is None:
                return
            if idx == 0:
                self.delegate("/usr/local/sbin/continent_bot_panel")
            elif idx in (1, 2, 3):
                op = ("start", "restart", "stop")[idx - 1]
                if op == "stop" and not ask_yes("Arreter le service bot Telegram ?"):
                    pause()
                    continue
                res2 = self.call(core.service_action, self.actor, "bot", op) or (False, "Erreur")
                self._show_result("SERVICE BOT", res2)
            elif idx == 4:
                res2 = self.call(core.read_logs, self.actor, "bot", 60)
                txt = res2[1] if isinstance(res2, tuple) else "Erreur"
                show("JOURNAL BOT TELEGRAM", str(txt).splitlines()[-45:] or ["(vide)"])
                pause()


def render_selfcheck():
    """Verifie l'alignement des cadres (courts, longs, erreurs, menus) sans terminal."""
    problems = []
    saved = os.environ.get("CONTINENT_ASCII")
    for mode in ("0", "1"):
        os.environ["CONTINENT_ASCII"] = mode
        for width in (42, 55, 78, 100):
            samples = [
                ("TEST", ["court"]),
                ("TITRE TRES LONG " * 6,
                 ["ligne tres longue sans espaces " * 8,
                  " erreur: conflit de port 443/tcp avec nginx " * 3, ""]),
                ("MENU", ["[01] Creer un compte", "[02] Lister les comptes",
                          "[03] Domaine tres long : " + "a" * 120]),
            ]
            for title, lines in samples:
                box = box_lines(title, lines, width=width)
                lens = {display_width(strip_ansi(l)) for l in box}
                if lens != {width}:
                    problems.append("largeur irreguliere %s (width=%d): %s" % (lens, width, title))
                if len(box) < 3:
                    problems.append("cadre incomplet (width=%d): %s" % (width, title))
                if mode == "1":
                    for l in box:
                        if any(ord(ch) > 127 for ch in l):
                            problems.append("caractere non ASCII en mode ASCII: %r" % l)
                            break
    if saved is None:
        os.environ.pop("CONTINENT_ASCII", None)
    else:
        os.environ["CONTINENT_ASCII"] = saved
    return problems


def main():
    args = sys.argv[1:]
    if "--check" in args:
        problems = render_selfcheck()
        if problems:
            for p in problems:
                print("ECHEC:", p)
            sys.exit(1)
        print("OK: cadres alignes (UTF-8 et ASCII, largeurs 42/55/78/100)")
        return
    con = Console()
    try:
        if "--protocol" in args:
            con.protocol_menu(args[args.index("--protocol") + 1])
            return
        if "--section" in args:
            sec = args[args.index("--section") + 1]
            fn = {"ports": con.ports_menu, "configs": con.configs_menu,
                  "users": con.users_menu, "backup": con.backup_menu,
                  "restore": con.restore_menu, "domain": con.domain_menu,
                  "services": con.services_menu, "logs": con.logs_menu,
                  "panel": con.panel_menu, "accounts": con.accounts_center,
                  "certs": con.certs_menu, "nodes": con.nodes_menu,
                  "firewall": con.firewall_menu, "paths": con.paths_menu,
                  "quotas": con.quotas_menu, "resellers": con.resellers_menu,
                  "statistics": con.statistics_menu, "system": con.system_info_menu,
                  "security": con.security_menu, "installation": con.installation_menu,
                  "update": con.update_menu, "license": con.license_menu}.get(sec)
            if fn:
                fn()
            return
        con.run()
    except (KeyboardInterrupt, ConsoleExit):
        return


if __name__ == "__main__":
    main()
