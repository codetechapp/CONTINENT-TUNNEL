"""CONTINENT TUNNEL - sauvegarde et restauration completes.

Format: archive tar.gz (ou .enc chiffree AES-256 via openssl si phrase secrète).
Contenu: base SQLite (mots de passe hashes PBKDF2, aucun mot de passe en clair),
manifeste versionne, empreintes SHA-256 de chaque fichier.
La restauration verifie l'integrite, sauvegarde l'etat courant, adapte les
parametres reseau au nouveau serveur et peut revenir en arriere.
"""
import hashlib
import io
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import tarfile
import tempfile
from datetime import datetime

import store
from store import audit, now

FORMAT_VERSION = 1


class BackupError(Exception):
    pass


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _openssl_available():
    return shutil.which("openssl") is not None


def _encrypt(src, dst, passphrase):
    if not _openssl_available():
        raise BackupError("openssl introuvable : chiffrement impossible.")
    res = subprocess.run(
        ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-salt", "-in", src, "-out", dst,
         "-pass", "stdin"],
        input=passphrase, capture_output=True, text=True)
    if res.returncode != 0:
        raise BackupError("Chiffrement echoue: " + (res.stderr or "").strip()[:200])


def _decrypt(src, dst, passphrase):
    if not _openssl_available():
        raise BackupError("openssl introuvable : dechiffrement impossible.")
    res = subprocess.run(
        ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-in", src, "-out", dst,
         "-pass", "stdin"],
        input=passphrase, capture_output=True, text=True)
    if res.returncode != 0:
        raise BackupError("Mot de passe incorrect ou archive corrompue.")


def _sqlite_snapshot(dst_path):
    src = sqlite3.connect(store.DB_PATH, timeout=30)
    try:
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def _db_counts(db_path):
    try:
        con = sqlite3.connect(db_path)
        try:
            out = {}
            for table in ("users", "clients", "configs", "tg_users", "conversations",
                          "messages", "access_requests"):
                try:
                    out[table] = con.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
                except Exception:
                    out[table] = None
            return out
        finally:
            con.close()
    except Exception:
        return None


def _is_encrypted_file(path):
    try:
        with open(path, "rb") as f:
            return f.read(8) == b"Salted__"
    except OSError:
        return False


def create_backup(actor=None, passphrase=None, note=""):
    if actor is not None:
        if actor.get("role") != "owner":
            raise PermissionError("Reserve au proprietaire.")
    store.init_db()
    os.makedirs(store.BACKUP_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    work = tempfile.mkdtemp(prefix="continent-bk-")
    try:
        db_snap = os.path.join(work, "continent.db")
        _sqlite_snapshot(db_snap)
        domain = store.get_setting("domain", "")
        manifest = {
            "format": "continent-tunnel-backup",
            "format_version": FORMAT_VERSION,
            "created_at": now(),
            "app_version": _version(),
            "hostname": socket.gethostname(),
            "domain": domain,
            "note": str(note or ""),
            "encrypted": bool(passphrase),
            "files": {},
        }
        files = [("continent.db", db_snap)]
        if os.path.exists(store.XRAY_CONFIG):
            files.append(("etc/xray/config.json", store.XRAY_CONFIG))
        for arc, src in files:
            manifest["files"][arc] = {"sha256": _sha256_file(src), "size": os.path.getsize(src)}
        manifest_path = os.path.join(work, "manifest.json")
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        raw_tar = os.path.join(work, "backup.tar.gz")
        with tarfile.open(raw_tar, "w:gz") as tar:
            tar.add(manifest_path, arcname="manifest.json")
            for arc, src in files:
                tar.add(src, arcname=arc)
        ext = ".tar.gz.enc" if passphrase else ".tar.gz"
        final = os.path.join(store.BACKUP_DIR, "backup-%s%s" % (stamp, ext))
        if passphrase:
            _encrypt(raw_tar, final, passphrase)
        else:
            shutil.copyfile(raw_tar, final)
        os.chmod(final, 0o600)
        # Conserve les 10 dernieres archives.
        archs = sorted([f for f in os.listdir(store.BACKUP_DIR)
                        if f.startswith("backup-") and (f.endswith(".tar.gz") or f.endswith(".enc"))])
        for old in archs[:-10]:
            try:
                os.unlink(os.path.join(store.BACKUP_DIR, old))
            except OSError:
                pass
        size = os.path.getsize(final)
        if actor is not None:
            audit(actor["username"], actor["role"], "backup_create", os.path.basename(final),
                  "ok", "%d octets" % size)
        return True, {"file": final, "name": os.path.basename(final), "size": size,
                      "encrypted": bool(passphrase), "created_at": manifest["created_at"],
                      "counts": _db_counts(db_snap)}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _version():
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "version")) as f:
            return f.read().strip()
    except Exception:
        return "unknown"


def list_backups(actor=None):
    if actor is not None and actor.get("role") != "owner":
        raise PermissionError("Reserve au proprietaire.")
    out = []
    d = store.BACKUP_DIR
    if os.path.isdir(d):
        for name in sorted(os.listdir(d), reverse=True):
            if not (name.startswith("backup-") and (name.endswith(".tar.gz") or name.endswith(".enc"))):
                continue
            p = os.path.join(d, name)
            out.append({
                "name": name, "file": p, "size": os.path.getsize(p),
                "encrypted": name.endswith(".enc"),
                "modified": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M:%S"),
            })
    return True, out


def _safe_members(tar):
    for m in tar.getmembers():
        name = m.name.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/") or m.issym() or m.islnk():
            raise BackupError("Archive refusee : chemin dangereux (%s)." % m.name)


def _read_manifest_and_extract(path, passphrase, work):
    """Retourne (manifest, dossier extrait, chemin db)."""
    tar_path = path
    if _is_encrypted_file(path):
        if not passphrase:
            raise BackupError("Archive chiffree : phrase secrete requise.")
        tar_path = os.path.join(work, "decrypted.tar.gz")
        _decrypt(path, tar_path, passphrase)
    elif path.endswith(".enc") or passphrase:
        raise BackupError("Format chiffre attendu.")
    try:
        with tarfile.open(tar_path, "r:gz") as tar:
            _safe_members(tar)
            tar.extractall(work)
    except BackupError:
        raise
    except Exception:
        raise BackupError("Archive corrompue ou format invalide.")
    mpath = os.path.join(work, "manifest.json")
    if not os.path.exists(mpath):
        raise BackupError("Manifeste absent : archive invalide.")
    try:
        with open(mpath, "r", encoding="utf-8") as f:
            manifest = json.load(f)
    except Exception:
        raise BackupError("Manifeste illisible.")
    if manifest.get("format") != "continent-tunnel-backup":
        raise BackupError("Format de sauvegarde non reconnu.")
    if int(manifest.get("format_version", 0)) > FORMAT_VERSION:
        raise BackupError("Sauvegarde trop recente (version %s > %s)." %
                          (manifest.get("format_version"), FORMAT_VERSION))
    for arc, meta in (manifest.get("files") or {}).items():
        if arc.startswith("/") or ".." in arc.split("/"):
            raise BackupError("Chemin de fichier invalide dans le manifeste.")
        fp = os.path.join(work, arc.replace("/", os.sep))
        if not os.path.exists(fp):
            raise BackupError("Fichier manquant dans l'archive: %s" % arc)
        if _sha256_file(fp) != meta.get("sha256"):
            raise BackupError("Integrite invalide (SHA-256): %s" % arc)
    db = os.path.join(work, "continent.db")
    if not os.path.exists(db):
        raise BackupError("Base de donnees absente de l'archive.")
    counts = _db_counts(db)
    if counts is None or counts.get("users") is None or counts.get("clients") is None:
        raise BackupError("Base de donnees invalide.")
    return manifest, work, db, counts


def restore_backup(actor, archive_path, passphrase=None):
    if actor.get("role") != "owner":
        raise PermissionError("Reserve au proprietaire.")
    if not os.path.isfile(archive_path):
        return False, "Archive introuvable."
    work = tempfile.mkdtemp(prefix="continent-rs-")
    pre_backup = None
    try:
        manifest, root, db_new, counts = _read_manifest_and_extract(archive_path, passphrase, work)
        # 1. Sauvegarde de l'etat courant (retour arriere).
        ok, info = create_backup(actor=None, note="avant restauration")
        pre_backup = info["file"]
        # 2. Remplacement de la base (snapshot atomique dans la base vivante).
        src = sqlite3.connect(db_new)
        try:
            store.init_db()
            dst = sqlite3.connect(store.DB_PATH, timeout=30)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        # 3. Adaptation reseau : on garde le domaine actuel du serveur cible.
        current_domain = store.get_setting("domain", "")
        old_domain = manifest.get("domain") or ""
        warnings = []
        if current_domain:
            store.set_setting("domain", current_domain)
        elif old_domain:
            warnings.append("Aucun domaine configure sur ce serveur : ancien domaine %s conserve." % old_domain)
        if old_domain and current_domain and old_domain != current_domain:
            warnings.append("Domaine adapte: %s -> %s (verifiez DNS et certificat)." % (old_domain, current_domain))
        # 4. Verification des ports / certificats sur le nouveau serveur.
        import configs_core
        import xray_core
        adapted = []
        for cfg in store.query("SELECT * FROM configs"):
            c2 = dict(cfg)
            c2["extra"] = {}
            if int(cfg["enabled"]):
                conflicts = configs_core._check_ports(c2, exclude_id=cfg["id"])
                if conflicts:
                    with store.transaction() as con:
                        con.execute("UPDATE configs SET enabled=0 WHERE id=?", (cfg["id"],))
                    adapted.append({
                        "config": cfg["name"],
                        "action": "desactivee (conflit de port sur ce serveur)",
                        "detail": [c["service"] for c in conflicts],
                    })
                elif cfg["security"] == "tls" and cfg.get("cert") and not os.path.exists(cfg["cert"]):
                    warnings.append("Certificat absent pour %s (%s) : a regenerer." % (cfg["name"], cfg["cert"]))
        # 5. Application au moteur, retour arriere en cas d'echec.
        try:
            ok_apply, msg = xray_core.apply()
        except Exception as exc:
            ok_apply, msg = False, str(exc)
        if not ok_apply:
            if pre_backup:
                _restore_db_only(pre_backup)
                try:
                    xray_core.apply()
                except Exception:
                    pass
            return False, {"message": "Restauration annulee, configuration precedente retablie: %s" % msg,
                           "rolled_back": True}
        if os.path.exists(store.PANEL_CONFIG):
            warnings.append("Panel : les utilisateurs sont dans la base restauree; reconnectez-vous.")
        report = {
            "restored_from": os.path.basename(archive_path),
            "backup_before_restore": os.path.basename(pre_backup) if pre_backup else None,
            "format_version": manifest.get("format_version"),
            "created_at": manifest.get("created_at"),
            "counts": counts,
            "domain": {"old": old_domain, "current": store.get_setting("domain", "")},
            "adapted_configs": adapted,
            "warnings": warnings,
            "message": "Restauration terminee.",
        }
        audit(actor["username"], actor["role"], "backup_restore", os.path.basename(archive_path),
              "ok", json.dumps(counts))
        return True, report
    except BackupError as exc:
        return False, str(exc)
    except Exception as exc:
        return False, "Echec de restauration: %s" % exc
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _restore_db_only(archive_path):
    work = tempfile.mkdtemp(prefix="continent-rb-")
    try:
        if _is_encrypted_file(archive_path):
            raise BackupError("Sauvegarde interne chiffree inattendue.")
        with tarfile.open(archive_path, "r:gz") as tar:
            _safe_members(tar)
            tar.extractall(work)
        db = os.path.join(work, "continent.db")
        src = sqlite3.connect(db)
        try:
            dst = sqlite3.connect(store.DB_PATH, timeout=30)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)
