"""Modjack — server web full-stack berbasis Python standard library."""

import json
import errno
import os
import re
import secrets
import traceback
import urllib.parse
import urllib.request
import zipfile
from datetime import timedelta
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie

import db
import views
from components import h, layout, icon
from db import (
    connect, hash_password, verify_password, slugify, unique_slug,
    iso, now, DEMO_PASSWORD, fetch_mod, fetch_user,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
MAX_BODY = 21 * 1024 * 1024

COVER_DARK = {
    "aetherfall": "#1a1030", "neon-drift": "#2a0a1c",
    "hollow-circuit": "#082420", "tani-valley": "#15210a",
    "skyforge-arena": "#2a1c04",
}

ALLOWED_EXT = {".zip", ".rar", ".7z", ".pak", ".json", ".mcpack"}


# --------------------------------------------------------------------------
# Util request
# --------------------------------------------------------------------------

def safe_next(value, fallback="/dashboard"):
    if not value or not value.startswith("/") or value.startswith("//"):
        return fallback
    return value


def parse_multipart(body, content_type):
    raw = (
        b"Content-Type: " + content_type.encode("latin-1")
        + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
    )
    msg = BytesParser(policy=email_policy).parsebytes(raw)
    fields, files = {}, {}
    if not msg.is_multipart():
        return fields, files
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename:
            files[name] = (filename, payload)
        else:
            charset = part.get_content_charset() or "utf-8"
            fields[name] = payload.decode(charset, "replace")
    return fields, files


def make_starter_zip(title, version, license_name):
    stored = f"upload-{secrets.token_hex(10)}.zip"
    path = os.path.join(db.UPLOAD_DIR, stored)
    readme = (
        f"{title}\n{'=' * len(title)}\n\n"
        f"Versi   : {version}\n"
        f"Lisensi : {license_name}\n"
        "Dibuat otomatis oleh Modjack.\n\n"
        "File contoh ini dibuat karena pengunggah tidak melampirkan arsip.\n"
        "Ganti dengan file mod asli pada rilis berikutnya.\n"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", readme)
    return stored, 1


def save_upload(upload):
    filename, data = upload
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return None, "Format file tidak didukung. Gunakan ZIP, RAR, 7Z, PAK, MCPACK, atau JSON."
    if not data:
        return None, "File yang diunggah kosong."
    stored = f"upload-{secrets.token_hex(10)}{ext}"
    with open(os.path.join(db.UPLOAD_DIR, stored), "wb") as fh:
        fh.write(data)
    size_kb = max(1, len(data) // 1024)
    return (stored, size_kb), None


def ensure_version_file(row):
    name = os.path.basename(row["stored_name"] or "")
    if not name:
        name = f"modjack-{row['id']}.zip"
    path = os.path.join(db.UPLOAD_DIR, name)
    if not os.path.exists(path):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "README.txt",
                f"{row['title']}\n\nVersi {row['version']}\nDibuat otomatis oleh Modjack.\n",
            )
    return path


# --------------------------------------------------------------------------
# Handler
# --------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "Modjack/1.0"
    protocol_version = "HTTP/1.1"

    # -- lifecycle ---------------------------------------------------------

    def do_GET(self):
        self._begin()
        con = connect()
        try:
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            query = urllib.parse.parse_qs(parsed.query)
            self.load_session(con)
            ctx = self.build_ctx(con, query)
            self.route_get(con, ctx, path, query)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.fail_500()
        finally:
            con.close()

    def do_POST(self):
        self._begin()
        con = connect()
        try:
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            self.load_session(con)
            ctx = self.build_ctx(con, {}, read_flash=False)
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self.close_connection = True
                self.send_html(self.error_page(ctx, 413, "File terlalu besar",
                                               "Batas unggahan demo adalah 20 MB."), 413)
                return
            body = self.rfile.read(length) if length else b""
            ctype = (self.headers.get("Content-Type") or "").lower()
            if ctype.startswith("multipart/form-data"):
                fields, files = parse_multipart(body, self.headers.get("Content-Type"))
            else:
                text = body.decode("utf-8", "replace")
                raw = urllib.parse.parse_qs(text, keep_blank_values=True)
                fields = {k: v[0] for k, v in raw.items()}
                files = {}
            if not self.check_csrf(ctx, fields.get("csrf", "")):
                self.send_html(self.error_page(
                    ctx, 400, "Sesi tidak valid",
                    "Token keamanan kedaluwarsa. Muat ulang halaman lalu coba lagi.",
                ), 400)
                return
            self.route_post(con, ctx, path, fields, files)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.fail_500()
        finally:
            con.close()

    def _begin(self):
        self.out_cookies = []
        self.user = None
        self.session = None
        self.flash = None
        self._clear_flash = False
        self.cookies = SimpleCookie()
        try:
            self.cookies.load(self.headers.get("Cookie") or "")
        except Exception:
            pass

    def cookie(self, name):
        morsel = self.cookies.get(name)
        return morsel.value if morsel else None

    def add_cookie(self, name, value, max_age=30 * 24 * 3600, http_only=True):
        parts = [
            f"{name}={value}",
            "Path=/",
            f"Max-Age={max_age}",
            "SameSite=Lax",
        ]
        if http_only:
            parts.append("HttpOnly")
        self.out_cookies.append("; ".join(parts))

    def set_flash(self, message, kind="ok"):
        payload = urllib.parse.quote(json.dumps({"m": message, "k": kind}), safe="")
        self.add_cookie("mj_flash", payload, max_age=120)
        self._clear_flash = False

    # -- sesi & ctx --------------------------------------------------------

    def load_session(self, con):
        token = self.cookie("mj_session")
        if not token or not re.fullmatch(r"[a-f0-9]{64}", token):
            return
        row = con.execute(
            """
            SELECT s.token, s.csrf, s.created_at AS session_created, u.*
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            return
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(row["session_created"])
            if now() - dt > timedelta(days=30):
                con.execute("DELETE FROM sessions WHERE token = ?", (token,))
                con.commit()
                return
        except Exception:
            pass
        self.user = row
        self.session = {"token": row["token"], "csrf": row["csrf"]}

    def build_ctx(self, con, query, read_flash=True):
        guest = self.cookie("mj_guest")
        if not guest:
            guest = secrets.token_hex(16)
            self.add_cookie("mj_guest", guest, max_age=365 * 24 * 3600)
        csrf = self.session["csrf"] if self.session else guest

        flash = None
        if read_flash:
            raw = self.cookie("mj_flash")
            if raw:
                self._clear_flash = True
                try:
                    data = json.loads(urllib.parse.unquote(raw))
                    if isinstance(data, dict) and data.get("m"):
                        flash = (str(data["m"])[:300], "err" if data.get("k") == "err" else "ok")
                except Exception:
                    flash = None

        return {
            "user": self.user,
            "csrf": csrf,
            "flash": flash,
            "q": (query.get("q") or [""])[0],
        }

    # -- respons -----------------------------------------------------------

    def send_html(self, html_doc, status=200):
        body = html_doc.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.emit_cookies()
        self.end_headers()
        self.wfile.write(body)

    def emit_cookies(self):
        if self._clear_flash:
            self.out_cookies.append("mj_flash=; Path=/; Max-Age=0; SameSite=Lax")
            self._clear_flash = False
        for cookie in self.out_cookies:
            self.send_header("Set-Cookie", cookie)
        self.out_cookies = []

    def redirect(self, location, status=303):
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.emit_cookies()
        self.end_headers()

    def send_bytes(self, data, content_type, filename=None):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            ascii_name = filename.encode("ascii", "ignore").decode() or "mod.zip"
            quoted = urllib.parse.quote(filename)
            self.send_header(
                "Content-Disposition",
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quoted}",
            )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.emit_cookies()
        self.end_headers()
        self.wfile.write(data)

    def fail_500(self):
        traceback.print_exc()
        try:
            self.out_cookies = getattr(self, "out_cookies", [])
            ctx = {"user": self.user, "csrf": "", "flash": None}
            self.send_html(self.error_page(
                ctx, 500, "Ada yang patah di dalam mesin",
                "Terjadi kesalahan di server. Coba muat ulang halaman.",
            ), 500)
        except Exception:
            pass

    def error_page(self, ctx, code, title, message):
        if ctx.get("user") is None:
            ctx["csrf"] = ctx.get("csrf") or ""
        body = f"""
        <div class="wrap page">
          <div class="error-page">
            <span class="error-code">{code}</span>
            <h1>{h(title)}</h1>
            <p>{h(message)}</p>
            <div class="hero-actions">
              <a class="btn btn-primary" href="/">Kembali ke beranda</a>
              <a class="btn btn-outline" href="/mods">Jelajahi mod</a>
            </div>
          </div>
        </div>
        """
        return layout(title, body, ctx)

    # -- routing GET -------------------------------------------------------

    def route_get(self, con, ctx, path, query):
        if path.startswith("/static/"):
            self.serve_static(path)
            return

        if path == "/":
            self.send_html(views.home(con, ctx))
            return
        if path == "/mods":
            self.send_html(views.catalog(
                con, ctx,
                q=(query.get("q") or [""])[0],
                game=(query.get("game") or [""])[0],
                cat=(query.get("cat") or [""])[0],
                sort=(query.get("sort") or ["populer"])[0],
            ))
            return
        if path == "/mods/new":
            if not self.require_login(con, ctx, "/mods/new"):
                return
            prefill = {"game": (query.get("game") or [""])[0]}
            self.send_html(views.mod_form(con, ctx, values=prefill))
            return
        if path == "/modders":
            self.send_html(views.modders(con, ctx))
            return
        if path == "/games":
            self.send_html(views.games(con, ctx))
            return
        if path == "/dashboard":
            if not self.require_login(con, ctx, "/dashboard"):
                return
            self.send_html(views.dashboard(con, ctx))
            return
        if path == "/settings":
            if not self.require_login(con, ctx, "/settings"):
                return
            self.send_html(views.settings_page(con, ctx))
            return
        if path == "/login":
            if self.user:
                self.redirect("/dashboard")
                return
            self.send_html(views.auth_page(con, ctx, "login", values={
                "next": safe_next((query.get("next") or [""])[0], ""),
            }))
            return
        if path == "/register":
            if self.user:
                self.redirect("/dashboard")
                return
            self.send_html(views.auth_page(con, ctx, "register"))
            return
        if path == "/tentang":
            self.send_html(views.about(con, ctx))
            return
        if path == "/health":
            self.send_bytes(json.dumps({"ok": True, "app": "modjack"}).encode(),
                            "application/json")
            return

        m = re.fullmatch(r"/mods/([A-Za-z0-9-]+)", path)
        if m:
            page = views.mod_detail(con, ctx, m.group(1))
            if page is None:
                self.not_found(con, ctx)
            else:
                self.send_html(page)
            return

        m = re.fullmatch(r"/mods/([A-Za-z0-9-]+)/edit", path)
        if m:
            mod = fetch_mod(con, m.group(1))
            if not mod:
                self.not_found(con, ctx)
                return
            if not self.require_login(con, ctx, path):
                return
            if self.user["id"] != mod["author_id"]:
                self.send_html(self.error_page(ctx, 403, "Bukan modmu",
                                               "Hanya pemilik mod yang bisa mengelola halaman ini."), 403)
                return
            self.send_html(views.mod_form(con, ctx, mod=mod, edit=True))
            return

        m = re.fullmatch(r"/download/(\d+)", path)
        if m:
            self.handle_download(con, int(m.group(1)))
            return

        m = re.fullmatch(r"/u/([A-Za-z0-9_.-]+)", path)
        if m:
            page = views.profile(con, ctx, m.group(1))
            if page is None:
                self.not_found(con, ctx)
            else:
                self.send_html(page)
            return

        m = re.fullmatch(r"/game/([a-z0-9-]+)", path)
        if m:
            page = views.game_hub(con, ctx, m.group(1))
            if page is None:
                self.not_found(con, ctx)
            else:
                self.send_html(page)
            return

        self.not_found(con, ctx)

    # -- routing POST ------------------------------------------------------

    def route_post(self, con, ctx, path, fields, files):
        if path == "/login":
            self.post_login(con, ctx, fields)
            return
        if path == "/register":
            self.post_register(con, ctx, fields)
            return
        if path == "/logout":
            self.post_logout(con, ctx)
            return
        if path == "/mods/new":
            self.post_new_mod(con, ctx, fields, files)
            return
        if path == "/settings":
            self.post_settings(con, ctx, fields)
            return
        if path == "/settings/password":
            self.post_password(con, ctx, fields)
            return

        m = re.fullmatch(r"/mods/([A-Za-z0-9-]+)/rate", path)
        if m:
            self.post_rate(con, ctx, m.group(1), fields)
            return
        m = re.fullmatch(r"/mods/([A-Za-z0-9-]+)/comment", path)
        if m:
            self.post_comment(con, ctx, m.group(1), fields)
            return
        m = re.fullmatch(r"/mods/([A-Za-z0-9-]+)/edit", path)
        if m:
            self.post_edit_mod(con, ctx, m.group(1), fields, files)
            return
        m = re.fullmatch(r"/mods/([A-Za-z0-9-]+)/delete", path)
        if m:
            self.post_delete_mod(con, ctx, m.group(1))
            return
        m = re.fullmatch(r"/comments/(\d+)/delete", path)
        if m:
            self.post_delete_comment(con, ctx, int(m.group(1)))
            return
        m = re.fullmatch(r"/u/([A-Za-z0-9_.-]+)/follow", path)
        if m:
            self.post_follow(con, ctx, m.group(1))
            return

        self.not_found(con, ctx)

    # -- helper ------------------------------------------------------------

    def require_login(self, con, ctx, next_path):
        if self.user:
            return True
        self.redirect("/login?next=" + urllib.parse.quote(next_path))
        return False

    def check_csrf(self, ctx, token):
        expected = ctx.get("csrf") or ""
        return bool(expected) and secrets.compare_digest(str(token), str(expected))

    def not_found(self, con, ctx):
        page, status = views.not_found(con, ctx)
        self.send_html(page, status)

    def serve_static(self, path):
        name = os.path.basename(path)
        if name not in ("style.css", "app.js"):
            self.send_error(404)
            return
        file_path = os.path.join(STATIC_DIR, name)
        if not os.path.exists(file_path):
            self.send_error(404)
            return
        with open(file_path, "rb") as fh:
            data = fh.read()
        ctype = "text/css; charset=utf-8" if name.endswith(".css") else "application/javascript; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=300")
        self.end_headers()
        self.wfile.write(data)

    def handle_download(self, con, version_id):
        row = con.execute(
            """
            SELECT v.*, m.title, m.slug FROM versions v
            JOIN mods m ON m.id = v.mod_id WHERE v.id = ?
            """,
            (version_id,),
        ).fetchone()
        if not row:
            ctx = {"user": self.user, "csrf": "", "flash": None}
            self.send_html(self.error_page(ctx, 404, "File tidak ditemukan",
                                           "Versi mod ini tidak ada di database."), 404)
            return
        con.execute("UPDATE versions SET downloads = downloads + 1 WHERE id = ?", (version_id,))
        con.execute("UPDATE mods SET downloads = downloads + 1 WHERE id = ?", (row["mod_id"],))
        con.commit()
        path = ensure_version_file(row)
        with open(path, "rb") as fh:
            data = fh.read()
        self.send_bytes(data, "application/zip", row["file_name"])

    def back_to(self, fallback):
        ref = self.headers.get("Referer") or ""
        if ref:
            parsed = urllib.parse.urlsplit(ref)
            if parsed.netloc in ("", self.headers.get("Host", "")):
                target = parsed.path + (("?" + parsed.query) if parsed.query else "")
                if target.startswith("/"):
                    return target
        return fallback

    # -- auth --------------------------------------------------------------

    def start_session(self, con, user_id):
        token = secrets.token_hex(32)
        csrf = secrets.token_hex(24)
        con.execute(
            "INSERT INTO sessions (token, user_id, csrf, created_at) VALUES (?,?,?,?)",
            (token, user_id, csrf, iso(now())),
        )
        con.commit()
        self.add_cookie("mj_session", token, max_age=30 * 24 * 3600)

    def post_login(self, con, ctx, fields):
        identifier = (fields.get("identifier") or "").strip()
        password = fields.get("password") or ""
        next_path = safe_next(fields.get("next"), "/dashboard")
        user = con.execute(
            "SELECT * FROM users WHERE email = ? OR username = ?",
            (identifier, identifier),
        ).fetchone()
        if not user or not verify_password(password, user["password"]):
            self.send_html(views.auth_page(
                con, ctx, "login", error="Email/username atau kata sandi salah.",
                values={"identifier": identifier, "next": fields.get("next", "")},
            ), 401)
            return
        self.start_session(con, user["id"])
        self.set_flash(f"Selamat datang kembali, {user['display_name']}.")
        self.redirect(next_path)

    def post_register(self, con, ctx, fields):
        display_name = (fields.get("display_name") or "").strip()
        username = (fields.get("username") or "").strip()
        email = (fields.get("email") or "").strip().lower()
        password = fields.get("password") or ""
        password2 = fields.get("password2") or ""
        values = {
            "display_name": display_name, "username": username, "email": email,
        }
        errors = []
        if not (2 <= len(display_name) <= 40):
            errors.append("Nama tampilan harus 2–40 karakter.")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
            errors.append("Username harus 3–20 karakter: huruf, angka, atau garis bawah.")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            errors.append("Format email tidak valid.")
        if len(password) < 8:
            errors.append("Kata sandi minimal 8 karakter.")
        if password != password2:
            errors.append("Kata sandi dan ulangannya tidak sama.")
        if not errors:
            if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                errors.append("Username sudah dipakai. Coba yang lain.")
            if con.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                errors.append("Email sudah terdaftar. Gunakan email lain atau masuk.")

        if errors:
            page = views.auth_page(con, ctx, "register", error=errors[0], values=values)
            self.send_html(page, 400)
            return

        cur = con.execute(
            """INSERT INTO users (username, display_name, email, password, bio, avatar_color, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (username, display_name, email, hash_password(password),
             "", "#ff6a1f", iso(now())),
        )
        con.commit()
        self.start_session(con, cur.lastrowid)
        self.set_flash(f"Akun @{username} dibuat. Selamat datang di Modjack!")
        self.redirect("/dashboard")

    def post_logout(self, con, ctx):
        token = self.cookie("mj_session")
        if token:
            con.execute("DELETE FROM sessions WHERE token = ?", (token,))
            con.commit()
        self.add_cookie("mj_session", "", max_age=0)
        self.set_flash("Kamu sudah keluar. Sampai jumpa lagi.")
        self.redirect("/")

    # -- mod ---------------------------------------------------------------

    def validate_mod(self, con, fields, require_version=True):
        errors = []
        title = (fields.get("title") or "").strip()
        summary = (fields.get("summary") or "").strip()
        description = (fields.get("description") or "").strip()
        tags = (fields.get("tags") or "").strip()
        license_name = (fields.get("license") or "").strip() or "CC BY-NC-SA 4.0"
        game_slug = (fields.get("game") or "").strip()
        cat_slug = (fields.get("cat") or "").strip()
        version = (fields.get("version") or "").strip()
        changelog = (fields.get("changelog") or "").strip()

        if not (3 <= len(title) <= 80):
            errors.append("Judul harus 3–80 karakter.")
        if not (10 <= len(summary) <= 180):
            errors.append("Ringkasan harus 10–180 karakter.")
        if not (20 <= len(description) <= 6000):
            errors.append("Deskripsi harus 20–6000 karakter.")
        if len(tags) > 120:
            errors.append("Tag terlalu panjang (maks. 120 karakter).")
        if len(license_name) > 60:
            errors.append("Nama lisensi terlalu panjang.")
        if (require_version or version) and not re.fullmatch(r"[0-9A-Za-z._+-]{1,20}", version):
            errors.append("Nomor versi hanya boleh huruf, angka, titik, garis, plus (maks. 20).")
        if len(changelog) > 2000:
            errors.append("Changelog maksimal 2000 karakter.")

        game = con.execute("SELECT * FROM games WHERE slug = ?", (game_slug,)).fetchone()
        cat = con.execute("SELECT * FROM categories WHERE slug = ?", (cat_slug,)).fetchone()
        if not game:
            errors.append("Pilih game yang valid.")
        if not cat:
            errors.append("Pilih kategori yang valid.")

        tag_list = [t.strip() for t in tags.split(",") if t.strip()][:5]
        clean = {
            "title": title, "summary": summary, "description": description,
            "tags": ", ".join(tag_list), "license": license_name,
            "version": version, "changelog": changelog,
            "game": game, "cat": cat,
        }
        return clean, errors

    def post_new_mod(self, con, ctx, fields, files):
        if not self.user:
            self.redirect("/login?next=/mods/new")
            return
        clean, errors = self.validate_mod(con, fields)
        upload = files.get("file")
        if upload and upload[1]:
            saved, err = save_upload(upload)
            if err:
                errors.append(err)
        else:
            saved, err = None, None

        if errors:
            values = {k: fields.get(k, "") for k in
                      ("title", "summary", "description", "tags", "license", "version", "changelog", "game", "cat")}
            self.send_html(views.mod_form(con, ctx, values=values, errors=errors), 400)
            return

        game = clean["game"]
        base = slugify(clean["title"])
        slug = unique_slug(con, base)
        cover_a = COVER_DARK.get(game["slug"], "#16181d")
        cover_b = game["accent"]
        ts = iso(now())

        cur = con.execute(
            """INSERT INTO mods
               (slug, title, summary, description, game_id, category_id, author_id,
                license, tags, cover_a, cover_b, downloads, featured, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,0,0,?,?)""",
            (slug, clean["title"], clean["summary"], clean["description"],
             game["id"], clean["cat"]["id"], self.user["id"], clean["license"],
             clean["tags"], cover_a, cover_b, ts, ts),
        )
        mod_id = cur.lastrowid

        if saved:
            stored, size_kb = saved
        else:
            stored, size_kb = make_starter_zip(clean["title"], clean["version"], clean["license"])
        con.execute(
            """INSERT INTO versions
               (mod_id, version, changelog, file_name, stored_name, size_kb, downloads, created_at)
               VALUES (?,?,?,?,?,?,0,?)""",
            (mod_id, clean["version"], clean["changelog"] or "Rilis pertama.",
             f"{slug}-v{clean['version']}.zip", stored, size_kb, ts),
        )
        con.commit()
        self.set_flash("Mod berhasil diterbitkan. Bagikan ke komunitas!")
        self.redirect(f"/mods/{slug}")

    def post_edit_mod(self, con, ctx, slug, fields, files):
        mod = fetch_mod(con, slug)
        if not mod:
            self.not_found(con, ctx)
            return
        if not self.require_login(con, ctx, f"/mods/{slug}/edit"):
            return
        if self.user["id"] != mod["author_id"]:
            self.send_html(self.error_page(ctx, 403, "Bukan modmu",
                                           "Hanya pemilik mod yang bisa mengubahnya."), 403)
            return

        clean, errors = self.validate_mod(con, fields, require_version=False)
        version = clean["version"]
        existing = None
        if version:
            existing = con.execute(
                "SELECT 1 FROM versions WHERE mod_id = ? AND version = ?", (mod["id"], version)
            ).fetchone()

        upload = files.get("file")
        has_upload = bool(upload and upload[1])
        if has_upload and not version:
            errors.append("Isi nomor versi untuk mengunggah file versi baru.")
        elif has_upload and existing:
            errors.append(f"Versi {version} sudah ada. Gunakan nomor versi baru untuk file ini.")
        saved = None
        if has_upload and version and not existing:
            saved, err = save_upload(upload)
            if err:
                errors.append(err)

        if errors:
            values = {k: fields.get(k, "") for k in
                      ("title", "summary", "description", "tags", "license", "version", "changelog", "game", "cat")}
            self.send_html(views.mod_form(con, ctx, mod=mod, values=values, errors=errors, edit=True), 400)
            return

        game = clean["game"]
        con.execute(
            """UPDATE mods SET title=?, summary=?, description=?, game_id=?, category_id=?,
               license=?, tags=?, cover_a=?, cover_b=?, updated_at=? WHERE id=?""",
            (clean["title"], clean["summary"], clean["description"], game["id"],
             clean["cat"]["id"], clean["license"], clean["tags"],
             COVER_DARK.get(game["slug"], "#16181d"), game["accent"],
             iso(now()), mod["id"]),
        )

        if version and not existing:
            if saved:
                stored, size_kb = saved
            else:
                stored, size_kb = make_starter_zip(clean["title"], version, clean["license"])
            con.execute(
                """INSERT INTO versions
                   (mod_id, version, changelog, file_name, stored_name, size_kb, downloads, created_at)
                   VALUES (?,?,?,?,?,?,0,?)""",
                (mod["id"], version, clean["changelog"] or "Pembaruan.",
                 f"{mod['slug']}-v{version}.zip", stored, size_kb, iso(now())),
            )
            con.commit()
            self.set_flash(f"Mod diperbarui dan versi {version} dirilis.")
        else:
            con.commit()
            self.set_flash("Detail mod berhasil disimpan.")
        self.redirect(f"/mods/{mod['slug']}")

    def post_delete_mod(self, con, ctx, slug):
        mod = fetch_mod(con, slug)
        if not mod:
            self.not_found(con, ctx)
            return
        if not self.require_login(con, ctx, f"/mods/{slug}"):
            return
        if self.user["id"] != mod["author_id"]:
            self.send_html(self.error_page(ctx, 403, "Bukan modmu",
                                           "Hanya pemilik mod yang bisa menghapusnya."), 403)
            return
        con.execute("DELETE FROM mods WHERE id = ?", (mod["id"],))
        con.commit()
        self.set_flash(f"Mod “{mod['title']}” telah dihapus.")
        self.redirect("/dashboard")

    def post_rate(self, con, ctx, slug, fields):
        mod = fetch_mod(con, slug)
        if not mod:
            self.not_found(con, ctx)
            return
        if not self.require_login(con, ctx, f"/mods/{slug}"):
            return
        if self.user["id"] == mod["author_id"]:
            self.set_flash("Kamu tidak bisa menilai mod sendiri.", "err")
            self.redirect(f"/mods/{slug}")
            return
        try:
            score = int(fields.get("score") or 0)
        except ValueError:
            score = 0
        if score not in range(1, 6):
            self.set_flash("Pilih 1 sampai 5 bintang.", "err")
            self.redirect(f"/mods/{slug}")
            return
        con.execute(
            """INSERT INTO ratings (mod_id, user_id, score, created_at) VALUES (?,?,?,?)
               ON CONFLICT(mod_id, user_id) DO UPDATE SET score=excluded.score,
               created_at=excluded.created_at""",
            (mod["id"], self.user["id"], score, iso(now())),
        )
        con.commit()
        self.set_flash(f"Rating {score} bintang tersimpan.")
        self.redirect(f"/mods/{slug}#komentar")

    def post_comment(self, con, ctx, slug, fields):
        mod = fetch_mod(con, slug)
        if not mod:
            self.not_found(con, ctx)
            return
        if not self.require_login(con, ctx, f"/mods/{slug}"):
            return
        body = (fields.get("body") or "").strip()
        if not (2 <= len(body) <= 1000):
            self.set_flash("Komentar harus 2–1000 karakter.", "err")
            self.redirect(f"/mods/{slug}#komentar")
            return
        con.execute(
            "INSERT INTO comments (mod_id, user_id, body, created_at) VALUES (?,?,?,?)",
            (mod["id"], self.user["id"], body, iso(now())),
        )
        con.commit()
        self.set_flash("Komentar terkirim.")
        self.redirect(f"/mods/{slug}#komentar")

    def post_delete_comment(self, con, ctx, comment_id):
        row = con.execute(
            """SELECT c.*, m.slug, m.author_id FROM comments c
               JOIN mods m ON m.id = c.mod_id WHERE c.id = ?""",
            (comment_id,),
        ).fetchone()
        if not row:
            self.not_found(con, ctx)
            return
        if not self.require_login(con, ctx, f"/mods/{row['slug']}"):
            return
        if self.user["id"] not in (row["user_id"], row["author_id"]):
            self.send_html(self.error_page(ctx, 403, "Tidak diizinkan",
                                           "Kamu tidak berhak menghapus komentar ini."), 403)
            return
        con.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
        con.commit()
        self.set_flash("Komentar dihapus.")
        self.redirect(f"/mods/{row['slug']}#komentar")

    def post_follow(self, con, ctx, username):
        target = fetch_user(con, username)
        if not target:
            self.not_found(con, ctx)
            return
        if not self.require_login(con, ctx, f"/u/{username}"):
            return
        if target["id"] == self.user["id"]:
            self.set_flash("Kamu tidak bisa mengikuti diri sendiri.", "err")
            self.redirect("/dashboard")
            return
        existing = con.execute(
            "SELECT 1 FROM follows WHERE follower_id = ? AND following_id = ?",
            (self.user["id"], target["id"]),
        ).fetchone()
        if existing:
            con.execute(
                "DELETE FROM follows WHERE follower_id = ? AND following_id = ?",
                (self.user["id"], target["id"]),
            )
            message = f"Berhenti mengikuti @{target['username']}."
        else:
            con.execute(
                "INSERT INTO follows (follower_id, following_id, created_at) VALUES (?,?,?)",
                (self.user["id"], target["id"], iso(now())),
            )
            message = f"Sekarang mengikuti @{target['username']}."
        con.commit()
        self.set_flash(message)
        self.redirect(self.back_to(f"/u/{target['username']}"))

    # -- pengaturan --------------------------------------------------------

    def post_settings(self, con, ctx, fields):
        if not self.user:
            self.redirect("/login?next=/settings")
            return
        display_name = (fields.get("display_name") or "").strip()
        bio = (fields.get("bio") or "").strip()
        color = (fields.get("avatar_color") or "").strip()
        if not (2 <= len(display_name) <= 40):
            self.send_html(views.settings_page(
                con, ctx, error="Nama tampilan harus 2–40 karakter.",
                values={"display_name": display_name, "bio": bio, "avatar_color": color},
            ), 400)
            return
        if len(bio) > 500:
            self.send_html(views.settings_page(
                con, ctx, error="Bio maksimal 500 karakter.",
                values={"display_name": display_name, "bio": bio, "avatar_color": color},
            ), 400)
            return
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            color = self.user["avatar_color"]
        con.execute(
            "UPDATE users SET display_name=?, bio=?, avatar_color=? WHERE id=?",
            (display_name, bio, color, self.user["id"]),
        )
        con.commit()
        self.set_flash("Profil diperbarui.")
        self.redirect("/settings")

    def post_password(self, con, ctx, fields):
        if not self.user:
            self.redirect("/login?next=/settings")
            return
        current = fields.get("current") or ""
        new = fields.get("new") or ""
        new2 = fields.get("new2") or ""
        error = None
        if not verify_password(current, self.user["password"]):
            error = "Kata sandi saat ini salah."
        elif len(new) < 8:
            error = "Kata sandi baru minimal 8 karakter."
        elif new != new2:
            error = "Konfirmasi kata sandi baru tidak sama."
        if error:
            self.send_html(views.settings_page(con, ctx, error=error), 400)
            return
        con.execute(
            "UPDATE users SET password=? WHERE id=?",
            (hash_password(new), self.user["id"]),
        )
        con.commit()
        self.set_flash("Kata sandi berhasil diperbarui.")
        self.redirect("/settings")


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def main():
    db.init_db()
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "0.0.0.0")

    server, actual_port, already_running = bind_server(host, port)
    if already_running:
        print("=" * 60)
        print(f"  Modjack sudah berjalan di http://localhost:{actual_port}")
        print("  Tidak perlu dijalankan dua kali.")
        print("  Hentikan dengan ./stop.sh, atau jalankan ulang dengan:")
        print("      ./run.sh restart")
        print("=" * 60)
        return

    if actual_port != port:
        print(f"  Catatan: port {port} sedang dipakai aplikasi lain.")
        print(f"  Modjack otomatis memakai port {actual_port}.")

    print("=" * 56)
    print("  MODJACK — komunitas modder")
    print(f"  http://localhost:{actual_port}")
    print(f"  Demo: demo@modjack.id / {DEMO_PASSWORD}")
    print("=" * 56)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")
    finally:
        server.server_close()


def port_is_modjack(port):
    """Cek apakah port sudah melayani Modjack (bukan aplikasi lain)."""
    try:
        url = f"http://127.0.0.1:{port}/health"
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("app") == "modjack"
    except Exception:
        return False


def bind_server(host, port):
    """Bind port; kalau sudah dipakai Modjack, laporkan; kalau aplikasi lain,
    cari port berikutnya yang kosong."""
    try:
        return ThreadingHTTPServer((host, port), Handler), port, False
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        if port_is_modjack(port):
            return None, port, True
        for candidate in range(port + 1, port + 21):
            try:
                server = ThreadingHTTPServer((host, candidate), Handler)
                return server, candidate, False
            except OSError as inner:
                if inner.errno != errno.EADDRINUSE:
                    raise
        raise OSError(
            f"Tidak ada port kosong di rentang {port}–{port + 20}. "
            "Hentikan aplikasi lain atau jalankan dengan PORT lain, misalnya PORT=9000 ./run.sh"
        )


if __name__ == "__main__":
    main()
