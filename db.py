"""Data layer Modjack: skema, seed data, dan query umum."""

import hashlib
import os
import random
import re
import secrets
import sqlite3
import zipfile
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "modjack.db")

DEMO_PASSWORD = "modjack123"

SCHEMA = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL COLLATE NOCASE,
    display_name  TEXT NOT NULL,
    email         TEXT UNIQUE NOT NULL COLLATE NOCASE,
    password      TEXT NOT NULL,
    bio           TEXT NOT NULL DEFAULT '',
    avatar_color  TEXT NOT NULL DEFAULT '#ff6a1f',
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS games (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    tagline     TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    accent      TEXT NOT NULL DEFAULT '#ff6a1f',
    glyph       TEXT NOT NULL DEFAULT 'M'
);

CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    slug  TEXT UNIQUE NOT NULL,
    name  TEXT NOT NULL,
    icon  TEXT NOT NULL DEFAULT 'tag'
);

CREATE TABLE IF NOT EXISTS mods (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT UNIQUE NOT NULL,
    title       TEXT NOT NULL,
    summary     TEXT NOT NULL,
    description TEXT NOT NULL,
    game_id     INTEGER NOT NULL REFERENCES games(id),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    author_id   INTEGER NOT NULL REFERENCES users(id),
    license     TEXT NOT NULL DEFAULT 'CC BY-NC-SA 4.0',
    tags        TEXT NOT NULL DEFAULT '',
    cover_a     TEXT NOT NULL DEFAULT '#1a1d23',
    cover_b     TEXT NOT NULL DEFAULT '#ff6a1f',
    downloads   INTEGER NOT NULL DEFAULT 0,
    featured    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS versions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    mod_id      INTEGER NOT NULL REFERENCES mods(id) ON DELETE CASCADE,
    version     TEXT NOT NULL,
    changelog   TEXT NOT NULL DEFAULT '',
    file_name   TEXT NOT NULL,
    stored_name TEXT NOT NULL,
    size_kb     INTEGER NOT NULL DEFAULT 0,
    downloads   INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ratings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    mod_id     INTEGER NOT NULL REFERENCES mods(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score      INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    created_at TEXT NOT NULL,
    UNIQUE (mod_id, user_id)
);

CREATE TABLE IF NOT EXISTS comments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    mod_id     INTEGER NOT NULL REFERENCES mods(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS follows (
    follower_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    following_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at   TEXT NOT NULL,
    PRIMARY KEY (follower_id, following_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mods_game ON mods(game_id);
CREATE INDEX IF NOT EXISTS idx_mods_category ON mods(category_id);
CREATE INDEX IF NOT EXISTS idx_mods_author ON mods(author_id);
CREATE INDEX IF NOT EXISTS idx_versions_mod ON versions(mod_id);
CREATE INDEX IF NOT EXISTS idx_comments_mod ON comments(mod_id);
CREATE INDEX IF NOT EXISTS idx_ratings_mod ON ratings(mod_id);
"""

MOD_SELECT = """
SELECT m.*,
       g.name AS game_name, g.slug AS game_slug, g.accent AS game_accent,
       g.glyph AS game_glyph,
       c.name AS cat_name, c.slug AS cat_slug,
       u.username AS author_name, u.display_name AS author_display,
       u.avatar_color AS author_color,
       (SELECT COUNT(*) FROM ratings r WHERE r.mod_id = m.id) AS rating_count,
       (SELECT ROUND(AVG(r.score), 2) FROM ratings r WHERE r.mod_id = m.id) AS rating_avg,
       (SELECT COUNT(*) FROM comments cm WHERE cm.mod_id = m.id) AS comment_count,
       (SELECT v.version FROM versions v WHERE v.mod_id = m.id
            ORDER BY v.created_at DESC, v.id DESC LIMIT 1) AS latest_version,
       (SELECT v.size_kb FROM versions v WHERE v.mod_id = m.id
            ORDER BY v.created_at DESC, v.id DESC LIMIT 1) AS latest_size,
       (SELECT v.id FROM versions v WHERE v.mod_id = m.id
            ORDER BY v.created_at DESC, v.id DESC LIMIT 1) AS latest_version_id,
       (SELECT v.created_at FROM versions v WHERE v.mod_id = m.id
            ORDER BY v.created_at DESC, v.id DESC LIMIT 1) AS latest_at
FROM mods m
JOIN games g ON g.id = m.game_id
JOIN categories c ON c.id = m.category_id
JOIN users u ON u.id = m.author_id
"""


# --------------------------------------------------------------------------
# Koneksi & util
# --------------------------------------------------------------------------

def connect():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def now():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def days_ago(days, hours=0):
    return iso(now() - timedelta(days=days, hours=hours))


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("ascii"), 150_000
    ).hex()
    return f"{salt}${digest}"


def verify_password(password, stored):
    try:
        salt, expected = stored.split("$", 1)
    except (ValueError, AttributeError):
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("ascii"), 150_000
    ).hex()
    return secrets.compare_digest(digest, expected)


def slugify(value):
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "mod"


def unique_slug(con, base):
    slug = base
    n = 2
    while con.execute("SELECT 1 FROM mods WHERE slug = ?", (slug,)).fetchone():
        slug = f"{base}-{n}"
        n += 1
    return slug


# --------------------------------------------------------------------------
# Query umum
# --------------------------------------------------------------------------

def fetch_mods(con, where="WHERE 1 = 1", params=(), order="m.downloads DESC", limit=60):
    sql = f"{MOD_SELECT} {where} ORDER BY {order} LIMIT ?"
    return con.execute(sql, (*params, limit)).fetchall()


def fetch_mod(con, slug):
    return con.execute(f"{MOD_SELECT} WHERE m.slug = ?", (slug,)).fetchone()


def fetch_user(con, username):
    return con.execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()


def fetch_user_by_id(con, user_id):
    return con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def user_stats(con, user_id):
    row = con.execute(
        """
        SELECT COUNT(*) AS mod_count,
               COALESCE(SUM(downloads), 0) AS downloads
        FROM mods WHERE author_id = ?
        """,
        (user_id,),
    ).fetchone()
    rating = con.execute(
        """
        SELECT ROUND(AVG(r.score), 2) AS avg_score, COUNT(*) AS votes
        FROM ratings r JOIN mods m ON m.id = r.mod_id
        WHERE m.author_id = ?
        """,
        (user_id,),
    ).fetchone()
    followers = con.execute(
        "SELECT COUNT(*) AS n FROM follows WHERE following_id = ?", (user_id,)
    ).fetchone()["n"]
    return {
        "mods": row["mod_count"],
        "downloads": row["downloads"],
        "avg_score": rating["avg_score"],
        "votes": rating["votes"],
        "followers": followers,
    }


def top_modders(con, limit=6):
    return con.execute(
        """
        SELECT u.*,
               COUNT(DISTINCT m.id) AS mod_count,
               COALESCE(SUM(m.downloads), 0) AS downloads,
               (SELECT ROUND(AVG(r.score), 2) FROM ratings r
                    JOIN mods mm ON mm.id = r.mod_id
                    WHERE mm.author_id = u.id) AS avg_score,
               (SELECT COUNT(*) FROM follows f WHERE f.following_id = u.id) AS followers
        FROM users u
        LEFT JOIN mods m ON m.author_id = u.id
        GROUP BY u.id
        HAVING mod_count > 0
        ORDER BY downloads DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def site_stats(con):
    def one(sql):
        return con.execute(sql).fetchone()[0]
    return {
        "mods": one("SELECT COUNT(*) FROM mods"),
        "modders": one("SELECT COUNT(*) FROM users"),
        "games": one("SELECT COUNT(*) FROM games"),
        "downloads": one("SELECT COALESCE(SUM(downloads), 0) FROM mods"),
        "comments": one("SELECT COUNT(*) FROM comments"),
        "ratings": one("SELECT COUNT(*) FROM ratings"),
    }


# --------------------------------------------------------------------------
# Seed
# --------------------------------------------------------------------------

GAMES = [
    ("aetherfall", "Aetherfall", "Open-world fantasy RPG yang tidak pernah selesai kamu jelajahi.",
     "Dunia Aetherfall menyimpan ribuan rahasia di balik lembah kabut dan menara yang runtuh. Modding di sini artinya menulis ulang takdir.",
     "#8b6cff", "A"),
    ("neon-drift", "Neon Drift", "Racing arcade liar di jalanan kota yang tidak pernah tidur.",
     "Kecepatan, neon, dan sedikit gravitasi yang curang. Komunitas Neon Drift dikenal berani bereksperimen dengan fisika.",
     "#ff2e88", "N"),
    ("hollow-circuit", "Hollow Circuit", "Immersive sim cyberpunk tentang mesin yang bermimpi.",
     "Hollow Circuit memberi pemain kebebasan total — dan komunitas modder-nya memakai kebebasan itu sampai batas terakhir.",
     "#37e6c8", "H"),
    ("tani-valley", "Tani Valley", "Cozy farming sim yang bikin lupa waktu (dan lupa panen).",
     "Desa kecil, empat musim, dan tetangga yang terlalu ramah. Mod Tani Valley biasanya lahir dari keinginan sederhana: bikin semuanya lebih lucu.",
     "#b8e04a", "T"),
    ("skyforge-arena", "Skyforge Arena", "MOBA 4v4 di atas menara yang melayang di langit.",
     "Pertarungan cepat, pahlawan aneh, dan meta yang berubah tiap musim. Skyforge adalah surga bagi modder karakter dan UI.",
     "#ffb020", "S"),
]

CATEGORIES = [
    ("gameplay", "Gameplay", "gamepad"),
    ("senjata", "Senjata", "target"),
    ("kendaraan", "Kendaraan", "wheel"),
    ("tekstur", "Tekstur & Visual", "image"),
    ("ui", "Antarmuka", "layout"),
    ("audio", "Audio", "music"),
    ("karakter", "Karakter", "users"),
    ("total", "Total Conversion", "layers"),
    ("tools", "Tools", "wrench"),
]

USERS = [
    ("ranggamodz", "Rangga Pratama", "#ff6a1f",
     "Systems tinkerer. Enam tahun bikin RPG jadi lebih brutal, lalu menyesalinya. Ngoding sambil dengar gamelan lo-fi."),
    ("kirana.dev", "Kirana Devani", "#8b6cff",
     "Shader artist & lighting nerd. Obsesif soal hujan, kabut, dan lampu neon jam 2 pagi."),
    ("bayo_tekstur", "Bayo Saputra", "#b8e04a",
     "Texture pack dad. Prinsipnya sederhana: 4K atau pulang. Sedang belajar bikin material PBR yang benar."),
    ("sint4x", "Sinta Larasati", "#37e6c8",
     "Sound designer. Bikin ulang audio game jadi terasa seperti film pendek. Koleksi field recording-nya absurd."),
    ("pixelpaw", "Paw Anindita", "#ffb020",
     "Cozy game modder. Kalau ada yang serius, saya tambahkan kucing. Kadang dua."),
    ("dimas.dev", "Dimas Aryo", "#6ca8ff",
     "Suka bongkar file konfigurasi sampai ketemu angka yang bikin game terasa beda."),
    ("nadia_codes", "Nadia Prameswari", "#ff5c8a",
     "Programmer tools modding. Bikin hal rumit jadi satu klik, lalu dokumentasinya lupa."),
    ("kang_adit", "Adit Nugroho", "#ffd166",
     "Texture artist dari Bandung. Sedang mengejar material batu yang benar-benar terasa basah."),
    ("yosafat", "Yosafat Rio", "#c46cff",
     "Lore nerd. Membedah file dialog dan menyusun ulang cerita yang hilang dari game."),
    ("vela", "Vela Ardhana", "#4fe6b8",
     "UI/UX designer. Percaya HUD yang baik adalah HUD yang tidak perlu dijelaskan."),
    ("rizky", "Rizky Maulana", "#ffab5c",
     "Speedrunner dan modder fisika. Kalau ada cara memotong 3 detik, saya akan coba."),
    ("demo", "Demo User", "#9aa2ad",
     "Akun demo Modjack. Silakan pakai untuk mencoba rating, komentar, dan follow."),
]

MODS = [
    {
        "slug": "aetherfall-rebalance",
        "title": "Aetherfall Rebalance",
        "game": "aetherfall", "cat": "gameplay", "author": "ranggamodz",
        "summary": "Combat lebih berat, ekonomi lebih ketat, dan setiap level terasa layak diperjuangkan.",
        "description": """Aetherfall aslinya punya sistem combat yang menyenangkan, tapi setelah level 20 semuanya jadi terlalu mudah. Mod ini menulis ulang kurva progresi dari nol supaya setiap encounter terasa seperti keputusan.

Perubahan utamanya ada di tiga area: damage window musuh, biaya upgrade senjata, dan scarcity consumable. Kamu tidak bisa lagi spam potion — kamu harus memilih kapan bertahan dan kapan menyerang.

Yang baru di 1.3:
- Stamina roll memakai kurva baru, tidak lagi infinite di NG+
- Harga upgrade naik 40%, tapi loot dari mini-boss ikut naik
- Musuh elite punya telegraph serangan yang lebih jelas
- Opsi "Hardcore" terpisah: death = kehilangan item yang belum di-bank

Mod ini dibuat untuk pemain yang sudah menyelesaikan base game minimal sekali. Untuk first playthrough, saya sarankan pakai preset "Soft" lewat file konfigurasi.""",
        "license": "CC BY-NC-SA 4.0",
        "tags": "hardcore, balancing, combat, progression",
        "cover": ("#191027", "#8b6cff"), "days": 210, "downloads": 48213, "featured": 1,
        "versions": [
            ("1.3.2", 12, "Perbaikan crash saat load save lama.\nTuning ulang damage pedang dua tangan.\nMenambah preset Soft dan Hardcore.", 8640),
            ("1.3.0", 60, "Rombak total kurva stamina.\nHarga upgrade baru.\nLoot table mini-boss diperbarui.", 8210),
            ("1.2.4", 150, "Hotfix untuk boss terakhir.\nDokumentasi konfigurasi ditulis ulang.", 7690),
        ],
    },
    {
        "slug": "neon-drift-midnight-kit",
        "title": "Neon Drift: Midnight Kit",
        "game": "neon-drift", "cat": "kendaraan", "author": "kirana.dev",
        "summary": "Enam mobil baru, body kit eksperimental, dan fisika drift yang lebih gila untuk sesi tengah malam.",
        "description": """Midnight Kit adalah paket kendaraan yang lahir dari obsesi sederhana: bikin Neon Drift terasa seperti balapan di mimpi. Semua mobil di sini punya karakter sendiri, bukan sekadar angka lebih besar.

Fisika drift-nya saya tulis ulang dari nol. Grip berubah dinamis berdasarkan kecepatan dan sudut kemudi, jadi kamu bisa mempertahankan drift panjang tanpa feeling "menempel di rel".

Isi paket:
- 6 mobil baru dengan model dan suara unik
- 14 body kit, termasuk widebody dan konfigurasi tanpa atap
- Sistem ban baru: compound Soft, Medium, Hard
- Preset tuning siap pakai untuk tiap mobil
- Livery editor tambahan dengan 30 stiker bawaan

Catatan: mod ini butuh game versi 2.4 atau lebih baru. Untuk save lama, kendaraan baru akan muncul di garage setelah kamu menyelesaikan satu event apa pun.""",
        "license": "CC BY 4.0",
        "tags": "cars, drift, physics, tuning",
        "cover": ("#2a0a1c", "#ff2e88"), "days": 96, "downloads": 31980, "featured": 1,
        "versions": [
            ("2.1.0", 4, "Menambah mobil keenam: Kestrel GT.\nPerbaikan grip saat hujan.\nLivery baru.", 15400),
            ("2.0.2", 22, "Fix ban Medium yang terlalu licin.\nOptimasi model untuk GPU 4GB.", 14880),
            ("2.0.0", 48, "Rilis awal Midnight Kit.", 14120),
        ],
    },
    {
        "slug": "tani-valley-4k-textures",
        "title": "Tani Valley 4K Textures",
        "game": "tani-valley", "cat": "tekstur", "author": "bayo_tekstur",
        "summary": "Paket tekstur 4K PBR untuk seluruh desa: tanah, kayu, batu, sampai detail cat pagar yang mengelupas.",
        "description": """Ini paket tekstur yang saya kerjakan selama delapan bulan, satu pagar demi satu pagar. Tujuannya bukan sekadar menaikkan resolusi, tapi memberi material yang jujur — kayu yang punya serat, batu yang punya pori, dan cat yang mengelupas dengan alasan.

Semua tekstur dibuat ulang dari foto asli yang saya ambil di desa sekitar, lalu di-tile dan diolah jadi PBR.

Yang kamu dapat:
- 340+ tekstur 4K (albedo, normal, roughness, AO)
- Material tanah yang berubah sesuai musim
- Versi 2K untuk GPU kelas menengah
- File .blend sumber untuk editor material

Rekomendasi VRAM minimal 6GB untuk paket 4K. Kalau game kamu terasa berat, pakai installer dan pilih preset 2K — hasilnya masih jauh lebih tajam dari vanilla.""",
        "license": "CC BY 4.0",
        "tags": "4k, pbr, retexture, environment",
        "cover": ("#15210a", "#b8e04a"), "days": 140, "downloads": 27650, "featured": 1,
        "versions": [
            ("1.4.0", 9, "Material tanah musim gugur.\nFiks tile seam di batu candi.\nPreset 2K lebih ringan.", 24800),
            ("1.3.1", 45, "340 tekstur selesai.\nDokumentasi instalasi.", 23100),
            ("1.0.0", 120, "Rilis awal: 180 tekstur.", 15900),
        ],
    },
    {
        "slug": "hollow-circuit-ui-overhaul",
        "title": "Hollow Circuit UI Overhaul",
        "game": "hollow-circuit", "cat": "ui", "author": "sint4x",
        "summary": "Antarmuka dirombak jadi lebih bersih, lebih terbaca, dan tidak merusak imersi cyberpunk-nya.",
        "description": """Hollow Circuit punya estetika UI yang luar biasa, tapi setelah 40 jam bermain, beberapa elemen mulai mengganggu: teks terlalu kecil, ikon ambigu, dan minimap menutupi sudut pandang.

Overhaul ini mempertahankan bahasa visual aslinya, tapi merapikan hierarki informasinya. Semua elemen sekarang punya grid yang konsisten dan kontras yang memenuhi standar aksesibilitas.

Perubahan:
- Tipografi baru dengan skala yang lebih terbaca
- Minimap bisa dipindah, diperkecil, atau dimatikan
- Ikon status yang lebih jelas, termasuk 12 ikon baru
- Mode buta warna (deuteranopia, protanopia, tritanopia)
- Animasi transisi yang bisa dipercepat atau dimatikan

Mod ini tidak menyentuh gameplay sama sekali. Aman dipasang di tengah playthrough.""",
        "license": "MIT",
        "tags": "interface, accessibility, hud, typography",
        "cover": ("#082420", "#37e6c8"), "days": 72, "downloads": 19420, "featured": 0,
        "versions": [
            ("1.2.0", 7, "Mode buta warna.\nMinimap bisa dimatikan total.\n12 ikon status baru.", 3400),
            ("1.1.0", 30, "Tipografi baru.\nPerbaikan layout ultrawide.", 3100),
            ("1.0.0", 66, "Rilis awal.", 2800),
        ],
    },
    {
        "slug": "aetherfall-weather-suite",
        "title": "Aetherfall Weather Suite",
        "game": "aetherfall", "cat": "tekstur", "author": "kirana.dev",
        "summary": "Cuaca dinamis dengan hujan volumetric, badai petir, dan kabut pagi yang benar-benar mengubah suasana.",
        "description": """Saya selalu merasa Aetherfall terlalu sering cerah. Weather Suite menambahkan siklus cuaca penuh yang berjalan halus, lengkap dengan transisi, suara, dan efek permukaan basah.

Sistemnya modular: kamu bisa memakai preset "Cinematic" untuk screenshot, "Survival" kalau ingin cuaca memengaruhi gameplay, atau "Chill" kalau cuma ingin hujan sebagai latar.

Fitur:
- Hujan volumetric dengan ripple di genangan
- Badai petir dengan pencahayaan dinamis
- Kabut pagi yang terurai perlahan saat matahari naik
- Partikel debu dan serbuk sari di area terbuka
- Integrasi opsional: cuaca memengaruhi stamina dan visibilitas musuh

Semua efek bisa diatur lewat file JSON sederhana. Tidak perlu tool tambahan.""",
        "license": "CC BY-NC 4.0",
        "tags": "weather, rain, atmosphere, shaders",
        "cover": ("#101a2e", "#6ca8ff"), "days": 54, "downloads": 15330, "featured": 0,
        "versions": [
            ("1.1.0", 2, "Hujan volumetric v2.\nPreset Survival.\nFix refleksi di air.", 5200),
            ("1.0.1", 20, "Optimasi partikel.\nDokumentasi JSON.", 4900),
            ("1.0.0", 50, "Rilis awal.", 4700),
        ],
    },
    {
        "slug": "skyforge-new-heroes",
        "title": "Skyforge: New Heroes",
        "game": "skyforge-arena", "cat": "karakter", "author": "ranggamodz",
        "summary": "Empat pahlawan baru dengan kit lengkap, animasi, dan voice line — dibuat untuk mode kustom dan scrim komunitas.",
        "description": """Paket ini menambahkan empat pahlawan baru ke Skyforge Arena: Vela (support gravitasi), Kunda (tank tanah), Orin (assassin petir), dan Miko (mage kucing). Masing-masing punya kit lengkap dengan tiga skill, ultimate, dan talent tree.

Semua pahlawan dirancang untuk mode kustom dan scrim komunitas. Karena engine Skyforge membatasi matchmaking resmi, hero ini tidak akan muncul di ranked.

Detail:
- 4 hero, 16 skin alternatif
- Voice line dalam Bahasa Indonesia dan Inggris
- Animasi meniru rig resmi, jadi kompatibel dengan emote bawaan
- Balance spreadsheet terbuka untuk di-tweak
- Tool installer yang aman untuk revert

Saya sangat menyarankan membaca dokumen balance sebelum memakai di turnamen komunitas.""",
        "license": "CC BY-NC-SA 4.0",
        "tags": "heroes, characters, custom-mode, esports",
        "cover": ("#2a1c04", "#ffb020"), "days": 33, "downloads": 12870, "featured": 0,
        "versions": [
            ("1.0.2", 3, "Fix animasi ultimate Miko.\nVoice line Vela dirapikan.", 9800),
            ("1.0.1", 12, "Balance pass pertama.", 9500),
            ("1.0.0", 30, "Rilis awal empat hero.", 9100),
        ],
    },
    {
        "slug": "tani-valley-cozy-audio",
        "title": "Tani Valley Cozy Audio Pack",
        "game": "tani-valley", "cat": "audio", "author": "sint4x",
        "summary": "Rekaman lapangan asli dari desa: gemericik irigasi, jangkrik senja, dan suara hujan di atap seng.",
        "description": """Semua suara di paket ini direkam langsung di desa kakek saya selama dua minggu. Tidak ada sample library — hanya mikrofon, sepatu bot, dan kesabaran menunggu kodok berbunyi.

Tujuannya membuat Tani Valley terasa seperti tempat yang benar-benar ada. Musik latarnya juga saya gubah ulang dengan gamelan, suling, dan tekstur ambient yang lembut.

Isi paket:
- 120+ file audio ambient, semuanya loopable
- 8 track musik baru, masing-masing punya versi siang dan malam
- Suara langkah berbeda untuk tanah, rumput, batu, dan papan kayu
- Reverb alami dari ruang dan halaman
- Mixer preset untuk headphone dan speaker

Semua file 48kHz / 24-bit. Total sekitar 1,4GB.""",
        "license": "CC BY 4.0",
        "tags": "audio, ambient, music, field-recording",
        "cover": ("#1c2408", "#d8e04a"), "days": 88, "downloads": 11890, "featured": 0,
        "versions": [
            ("1.2.0", 11, "8 track musik baru.\nSuara langkah papan kayu.\nPreset mixer.", 1480),
            ("1.1.0", 40, "60 file ambient tambahan.", 1100),
            ("1.0.0", 80, "Rilis awal.", 820),
        ],
    },
    {
        "slug": "hollow-circuit-ghost-protocol",
        "title": "Hollow Circuit: Ghost Protocol",
        "game": "hollow-circuit", "cat": "total", "author": "sint4x",
        "summary": "Total conversion: satu district baru, enam misi, dan cerita tentang AI yang menolak dihapus.",
        "description": """Ghost Protocol adalah total conversion yang mengubah Hollow Circuit menjadi cerita pendek berdurasi sekitar delapan jam. Kamu bermain sebagai Echo, AI sisa yang bersembunyi di jaringan district lama dan harus memilih: kabur, atau membebaskan AI lain.

Kami membangun satu district baru dari nol: Pasar Bawah, labirin pasar malam yang sudah mati listrik. Enam misi utama, empat ending, dan sistem dialog yang memengaruhi siapa yang percaya padamu.

Yang perlu kamu tahu:
- Membutuhkan base game Hollow Circuit (versi 3.1+)
- Disarankan mulai dari save baru
- Total unduhan sekitar 6GB setelah ekstrak
- Ada mode "Story" (lebih mudah) dan "Ghost" (stealth ketat)
- Save base game tidak akan tersentuh; mod memakai slot terpisah

Ini proyek komunitas selama 14 bulan. Kalau menemukan bug, laporkan lewat komentar — kami masih aktif merilis patch.""",
        "license": "CC BY-NC-SA 4.0",
        "tags": "total-conversion, story, stealth, district",
        "cover": ("#1d0a24", "#c46cff"), "days": 26, "downloads": 9860, "featured": 0,
        "versions": [
            ("0.9.4", 1, "Fix progresi misi 5.\nEmpat ending sudah bisa dicapai.\nOptimasi loading district.", 6120),
            ("0.9.2", 8, "Misi 4 dan 5 selesai.\nVoice acting tambahan.", 5980),
            ("0.9.0", 20, "Beta publik pertama.", 5710),
        ],
    },
    {
        "slug": "neon-drift-photomode",
        "title": "Neon Drift Photomode Tools",
        "game": "neon-drift", "cat": "tools", "author": "pixelpaw",
        "summary": "Photomode tanpa batas: kamera bebas, DOF manual, dan ekspor 8K untuk wallpaper.",
        "description": """Photomode bawaan Neon Drift sebenarnya bagus, tapi terlalu dibatasi. Tool ini membuka semuanya: kamera bebas tanpa collision, waktu bisa dibekukan, dan ekspor resolusi tinggi dengan format PNG 16-bit.

Fitur:
- Kamera bebas dengan kecepatan variabel dan roll
- Kontrol manual untuk DOF, bloom, chromatic aberration
- Pembekuan waktu dan cuaca
- Ekspor hingga 8K, termasuk mode panorama 32:9
- Preset warna bergaya film
- Hotkey bisa diubah lewat file teks

Tool ini bekerja di mode single player. Jangan dipakai di lobby online — bukan karena dilarang, tapi karena kamera bebas bikin kamu menabrak orang.""",
        "license": "MIT",
        "tags": "photomode, camera, wallpaper, screenshot",
        "cover": ("#241019", "#ff5c8a"), "days": 19, "downloads": 8420, "featured": 0,
        "versions": [
            ("1.1.0", 2, "Ekspor 8K.\nPreset film baru.\nFix DOF di ultrawide.", 2100),
            ("1.0.0", 16, "Rilis awal.", 1900),
        ],
    },
    {
        "slug": "skyforge-clean-ui",
        "title": "Skyforge Clean UI",
        "game": "skyforge-arena", "cat": "ui", "author": "pixelpaw",
        "summary": "HUD lebih bersih, cooldown lebih jelas, dan minimap yang tidak lagi menutupi lane.",
        "description": """Skyforge punya banyak informasi penting yang tersembunyi di balik efek visual. Clean UI menyederhanakan HUD tanpa menghilangkan informasi: cooldown skill jadi lingkaran yang jelas, health bar musuh punya angka, dan efek Ultimate tidak lagi menutupi layar.

Fokus utama mod ini adalah keterbacaan di tengah teamfight. Semua elemen sudah diuji di resolusi 1080p sampai 4K.

Perubahan:
- Cooldown skill dengan angka detik
- Health bar dengan segmen 100 HP
- Efek ultimate dibuat lebih transparan
- Minimap bisa diperbesar 20%
- Timer objective lebih menonjol
- Mode warna untuk buta warna

Mod ini murni visual dan aman dipakai di ranked.""",
        "license": "CC BY 4.0",
        "tags": "hud, readability, ranked, accessibility",
        "cover": ("#241a04", "#ffd166"), "days": 47, "downloads": 7210, "featured": 0,
        "versions": [
            ("1.1.1", 6, "Fix overlap di resolusi 4K.\nTimer objective.", 1700),
            ("1.1.0", 24, "Mode buta warna.\nMinimap 20%.", 1600),
            ("1.0.0", 44, "Rilis awal.", 1400),
        ],
    },
    {
        "slug": "aetherfall-companions-plus",
        "title": "Aetherfall Companions Plus",
        "game": "aetherfall", "cat": "karakter", "author": "pixelpaw",
        "summary": "Tiga sahabat baru, dialog yang saling menimpali, dan satu kucing yang bisa ikut bertarung.",
        "description": """Saya suka companion di Aetherfall, tapi mereka jarang bicara satu sama lain. Mod ini menambahkan tiga karakter baru yang punya opini tentang dunia — dan tentang satu sama lain.

Ketiganya:
- **Nara**, mantan penjaga kota yang lebih percaya pada pedang daripada kata-kata
- **Bimo**, pemeta jalanan yang hafal setiap lorong dan setiap gosip
- **Ucil**, kucing oranye yang tidak dijelaskan asal-usulnya, dan itu memang disengaja

Mereka punya 400+ baris dialog, reaksi terhadap quest utama, dan komentar acak saat menjelajah. Ucil bisa dilatih untuk mengambil item kecil dan kadang-kadang mengejar kupu-kupu saat boss fight.

Mod ini kompatibel dengan Rebalance. Urutan load: Rebalance dulu, lalu Companions Plus.""",
        "license": "CC BY-NC 4.0",
        "tags": "companions, npc, dialogue, cat",
        "cover": ("#201408", "#ffab5c"), "days": 15, "downloads": 6940, "featured": 0,
        "versions": [
            ("1.0.1", 1, "Fix dialog Ucil saat hujan.\nReaksi quest baru.", 4600),
            ("1.0.0", 14, "Rilis awal tiga companion.", 4400),
        ],
    },
    {
        "slug": "hollow-circuit-weapon-reforge",
        "title": "Hollow Circuit Weapon Reforge",
        "game": "hollow-circuit", "cat": "senjata", "author": "ranggamodz",
        "summary": "Setiap senjata punya jalur upgrade sendiri, lengkap dengan trade-off yang bikin pilihan terasa penting.",
        "description": """Vanilla Hollow Circuit membuat semua senjata terasa bisa di-upgrade ke arah yang sama. Reforge memberi tiap senjata dua jalur upgrade yang saling bertentangan — dan tidak ada cara untuk mengambil keduanya.

Contoh: pistol modular bisa jadi "Rail" (damage tinggi, satu tembakan) atau "Swarm" (burst kecil, amunisi banyak). Pilihanmu mengubah cara kamu menyelesaikan misi, bukan cuma angka DPS.

Fitur:
- 11 senjata, masing-masing dua jalur
- 34 modul baru dengan model unik
- Sistem "heat" dan overheat untuk senjata energi
- Toolbench baru di safehouse
- Kompatibel dengan Ghost Protocol

Mod ini diuji dengan save baru dan save lama. Kalau kamu memuat save lama, senjata akan dikembalikan ke jalur dasar dan semua material upgrade dikembalikan penuh.""",
        "license": "CC BY-NC-SA 4.0",
        "tags": "weapons, upgrades, crafting, balance",
        "cover": ("#0a2220", "#4fe6b8"), "days": 63, "downloads": 6380, "featured": 0,
        "versions": [
            ("1.2.0", 5, "Toolbench baru.\n34 modul.\nKompatibel Ghost Protocol.", 3900),
            ("1.1.0", 28, "Tambah jalur untuk 4 senjata.", 3500),
            ("1.0.0", 60, "Rilis awal.", 3200),
        ],
    },
    {
        "slug": "tani-valley-festival-expansion",
        "title": "Tani Valley Festival Expansion",
        "game": "tani-valley", "cat": "gameplay", "author": "pixelpaw",
        "summary": "Empat festival baru, mini-game, dan alasan baru untuk berhenti bekerja dan menari di alun-alun.",
        "description": """Festival di Tani Valley adalah momen paling menyenangkan, tapi setelah tahun kedua semuanya terasa berulang. Expansion ini menambahkan empat festival baru yang masing-masing punya mini-game, hadiah, dan dialog unik dari penduduk.

Festival baru:
- **Pesta Layang-layang** (musim semi) — mini-game terbang dengan kontrol angin
- **Malam Kunang-kunang** (musim panas) — jelajah hutan sambil mengumpulkan cahaya
- **Panen Raya** (musim gugur) — lomba memasak dengan bahan yang kamu tanam sendiri
- **Pasar Es** (musim dingin) — membangun stan dan menawar barang

Setiap festival punya tiga tingkat hadiah dan satu cutscene pendek. Penduduk juga mendapat dialog baru yang berubah sesuai hubunganmu dengan mereka.

Tidak perlu save baru. Festival pertama akan muncul di musim berikutnya.""",
        "license": "CC BY-NC 4.0",
        "tags": "festival, minigames, npc, seasonal",
        "cover": ("#1c1a06", "#e8d44a"), "days": 9, "downloads": 5120, "featured": 0,
        "versions": [
            ("1.0.1", 1, "Fix hadiah festival musim dingin.\nDialog tambahan.", 2700),
            ("1.0.0", 7, "Rilis awal empat festival.", 2500),
        ],
    },
    {
        "slug": "tani-valley-quick-save",
        "title": "Tani Valley Quick Save Tools",
        "game": "tani-valley", "cat": "tools", "author": "demo",
        "summary": "Simpan dan muat posisi kapan saja, plus undo panen yang tidak sengaja.",
        "description": """Alat kecil yang saya buat karena terlalu sering memanen tanaman yang salah. Quick Save Tools menambahkan save slot cepat, undo panen, dan pengingat otomatis sebelum festival.

Fitur:
- Tiga slot quick save dengan hotkey
- Undo panen terakhir (hanya sekali per hari dalam game)
- Pengingat festival H-1 lewat jam di rumah
- Ekspor dan impor konfigurasi hotkey

Ini mod pertama saya, jadi kodenya masih sederhana dan sengaja tidak menyentuh sistem save utama. Kalau ada bug, tulis di komentar — saya masih belajar.""",
        "license": "MIT",
        "tags": "save, quality-of-life, tools",
        "cover": ("#12180a", "#9fd14a"), "days": 7, "downloads": 1280, "featured": 0,
        "versions": [
            ("1.0.1", 2, "Fix hotkey bentrok dengan menu inventory.\nTambah pengingat festival.", 640),
            ("1.0.0", 7, "Rilis awal tiga slot quick save.", 580),
        ],
    },
    {
        "slug": "neon-drift-synthwave-radio",
        "title": "Neon Drift Synthwave Radio",
        "game": "neon-drift", "cat": "audio", "author": "sint4x",
        "summary": "Dua puluh empat track synthwave orisinal, lengkap dengan DJ banter dan radio yang bisa dimatikan.",
        "description": """Radio bawaan Neon Drift enak, tapi setelah 30 jam, lagu yang sama mulai terasa seperti alarm. Saya menulis 24 track baru khusus untuk mod ini — semuanya orisinal, semuanya bisa diputar di menu radio dalam game.

Ada tiga stasiun: **Midnight FM** (synthwave klasik), **Chrome Wave** (lebih gelap dan industrial), dan **Sunset Loop** (chill, cocok untuk cruising). Tiap stasiun punya jingle dan segmen DJ singkat yang saya rekam sendiri.

Detail:
- 24 track orisinal, 48kHz / 24-bit
- 3 stasiun radio dengan jingle
- Integrasi dengan volume mixer game
- File .flac dan .mp3
- Lisensi bebas untuk video komunitas, cukup cantumkan kredit

Kalau kamu stream di Twitch, aman — tidak ada konten copyright pihak ketiga.""",
        "license": "CC BY 4.0",
        "tags": "music, synthwave, radio, streaming-safe",
        "cover": ("#1d0a1a", "#ff4fa3"), "days": 5, "downloads": 3480, "featured": 0,
        "versions": [
            ("1.1.0", 1, "Tambah 6 track dan stasiun Sunset Loop.", 990),
            ("1.0.0", 5, "Rilis awal 18 track.", 840),
        ],
    },
]

COMMENTS = [
    ("aetherfall-rebalance", "kirana.dev", "Rebalance-nya bikin NG+ kerasa baru. Tapi tolong tambahin preset buat yang baru pertama main, temanku nyerah di boss kedua.", 4),
    ("aetherfall-rebalance", "pixelpaw", "Preset Soft menyelamatkan hidupku. Sekarang aku bisa bilang ke semua orang bahwa aku main hardcore mode.", 9),
    ("aetherfall-rebalance", "bayo_tekstur", "Damage window musuh baru bikin combat terasa lebih adil, bukan cuma lebih lambat. Nice.", 20),
    ("neon-drift-midnight-kit", "ranggamodz", "Fisika drift-nya beneran beda. Aku butuh waktu sejam buat adaptasi dan itu bagus.", 3),
    ("neon-drift-midnight-kit", "sint4x", "Kestrel GT suaranya juara. Bisa minta versi tanpa backfire? Buat rekaman.", 8),
    ("tani-valley-4k-textures", "pixelpaw", "Pagar yang mengelupas itu... detail yang tidak pernah kusadari kubutuhkan.", 2),
    ("tani-valley-4k-textures", "kirana.dev", "Material tanah musim gugurnya luar biasa. Tolong jangan berhenti di 4K.", 6),
    ("hollow-circuit-ghost-protocol", "ranggamodz", "Misi 5 bikin aku duduk diam lima menit setelah selesai. Total conversion terbaik yang pernah kumainkan.", 2),
    ("hollow-circuit-ghost-protocol", "pixelpaw", "Ucil versi cyberpunk kapan? Becanda. Tapi serius, district Pasar Bawah luar biasa.", 5),
    ("hollow-circuit-ui-overhaul", "bayo_tekstur", "Mode buta warna akhirnya ada. Terima kasih, ini bukan hal kecil.", 3),
    ("skyforge-new-heroes", "kirana.dev", "Vela mainnya enak banget. Ult-nya bisa combo sama Miko, tolong jangan di-nerf.", 4),
    ("tani-valley-cozy-audio", "ranggamodz", "Suara hujan di atap seng itu bikin aku tidur, dalam artian bagus.", 10),
    ("tani-valley-cozy-audio", "pixelpaw", "Track malamnya sekarang jadi musik kerja daily-ku. Terima kasih sudah merekam semuanya sendiri.", 14),
    ("neon-drift-photomode", "kirana.dev", "Ekspor 8K-nya bersih. Aku sudah pakai buat wallpaper tiga monitor.", 2),
    ("skyforge-clean-ui", "ranggamodz", "Cooldown dengan angka menyelamatkan rank-ku, mungkin. Atau setidaknya egoku.", 5),
    ("aetherfall-companions-plus", "kirana.dev", "Ucil mengejar kupu-kupu saat boss fight adalah bug paling menggemaskan. Jangan diperbaiki.", 1),
    ("hollow-circuit-weapon-reforge", "sint4x", "Jalur Rail di pistol modular bikin stealth run terasa seperti puzzle. Suka.", 4),
    ("tani-valley-festival-expansion", "bayo_tekstur", "Pesta layang-layang-nya sederhana tapi nagih. Sudah tiga kali menang.", 2),
    ("neon-drift-synthwave-radio", "pixelpaw", "Chrome Wave + hujan = setup kerja ideal. Sudah diputar 40 kali.", 1),
    ("tani-valley-quick-save", "pixelpaw", "Undo panen adalah fitur yang tidak kusadari butuh sampai aku salah panen tiga kali sehari.", 1),
    ("aetherfall-rebalance", "dimas.dev", "Aku habiskan satu malam penuh mengutak-atik file konfigurasi mod ini. Tidak menyesal.", 7),
    ("hollow-circuit-ghost-protocol", "yosafat", "Dialog Pasar Bawah punya lapisan lore yang bahkan base game tidak punya. Luar biasa.", 3),
    ("tani-valley-4k-textures", "kang_adit", "Sebagai sesama texture artist, saya tahu berapa lama bikin 340 tekstur. Respect.", 11),
    ("neon-drift-midnight-kit", "rizky", "Setelah pakai fisika baru, waktu lap terbaikku turun dua detik. Atau mungkin aku cuma lebih berani.", 6),
    ("hollow-circuit-ui-overhaul", "vela", "Hierarki informasinya jauh lebih baik. Ini contoh overhaul UI yang paham kenapa UI itu ada.", 9),
    ("skyforge-new-heroes", "nadia_codes", "Kit Vela bersih banget implementasinya. Boleh lihat source-nya untuk belajar?", 5),
]

FOLLOWS = [
    ("demo", "ranggamodz"), ("demo", "kirana.dev"), ("demo", "pixelpaw"),
    ("kirana.dev", "ranggamodz"), ("kirana.dev", "pixelpaw"),
    ("ranggamodz", "kirana.dev"), ("bayo_tekstur", "pixelpaw"),
    ("sint4x", "kirana.dev"), ("pixelpaw", "sint4x"), ("pixelpaw", "bayo_tekstur"),
    ("dimas.dev", "ranggamodz"), ("dimas.dev", "sint4x"),
    ("nadia_codes", "vela"), ("kang_adit", "bayo_tekstur"),
    ("yosafat", "sint4x"), ("vela", "kirana.dev"),
    ("rizky", "kirana.dev"), ("rizky", "ranggamodz"),
]


def _write_seed_file(mod_slug, version, mod_title, license_name):
    stored = f"seed-{mod_slug}-{version}.zip".replace(".", "_", 1)
    path = os.path.join(UPLOAD_DIR, stored)
    if not os.path.exists(path):
        readme = (
            f"{mod_title}\n"
            f"{'=' * len(mod_title)}\n\n"
            f"Versi   : {version}\n"
            f"Lisensi : {license_name}\n"
            f"Platform: Modjack (demo)\n\n"
            "Ini adalah file contoh yang dibuat otomatis oleh Modjack.\n"
            "Di aplikasi nyata, file ini adalah arsip mod yang diunggah modder.\n\n"
            "Cara pasang (contoh):\n"
            "1. Ekstrak arsip ke folder mods game kamu.\n"
            "2. Aktifkan mod lewat menu pengaturan game.\n"
            "3. Mainkan dan jangan lupa beri rating di Modjack.\n\n"
            "Terima kasih sudah mendukung komunitas modder!\n"
        )
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("README.txt", readme)
            zf.writestr("INSTALL.txt", "Letakkan folder mod di direktori game, lalu aktifkan dari menu Mods.\n")
    return stored


def seed(con):
    t = now()
    con.executemany(
        "INSERT INTO games (slug, name, tagline, description, accent, glyph) VALUES (?,?,?,?,?,?)",
        GAMES,
    )
    con.executemany(
        "INSERT INTO categories (slug, name, icon) VALUES (?,?,?)",
        CATEGORIES,
    )

    for username, display_name, color, bio in USERS:
        con.execute(
            """INSERT INTO users (username, display_name, email, password, bio, avatar_color, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                username, display_name, f"{username}@modjack.id",
                hash_password(DEMO_PASSWORD), bio, color,
                iso(t - timedelta(days=random.Random(username).randint(180, 900))),
            ),
        )

    users = {r["username"]: r["id"] for r in con.execute("SELECT id, username FROM users")}
    games = {r["slug"]: r["id"] for r in con.execute("SELECT id, slug FROM games")}
    cats = {r["slug"]: r["id"] for r in con.execute("SELECT id, slug FROM categories")}

    rng = random.Random(2024)

    for mod in MODS:
        created = t - timedelta(days=mod["days"])
        updated = t - timedelta(days=mod["days"] - 3)
        cur = con.execute(
            """INSERT INTO mods
               (slug, title, summary, description, game_id, category_id, author_id,
                license, tags, cover_a, cover_b, downloads, featured, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                mod["slug"], mod["title"], mod["summary"], mod["description"],
                games[mod["game"]], cats[mod["cat"]], users[mod["author"]],
                mod["license"], mod["tags"], mod["cover"][0], mod["cover"][1],
                mod["downloads"], mod["featured"], iso(created), iso(updated),
            ),
        )
        mod_id = cur.lastrowid

        for idx, (version, ago, changelog, size_kb) in enumerate(mod["versions"]):
            stored = _write_seed_file(mod["slug"], version, mod["title"], mod["license"])
            con.execute(
                """INSERT INTO versions
                   (mod_id, version, changelog, file_name, stored_name, size_kb, downloads, created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    mod_id, version, changelog,
                    f"{mod['slug']}-v{version}.zip", stored, size_kb,
                    max(12, int(mod["downloads"] / (idx + 1.7))),
                    iso(t - timedelta(days=ago)),
                ),
            )

        # rating deterministik
        candidates = [u for u in users if u != mod["author"]]
        chosen = rng.sample(candidates, k=rng.randint(3, len(candidates)))
        for username in chosen:
            score = rng.choices([5, 4, 3, 2], weights=[55, 30, 12, 3])[0]
            con.execute(
                "INSERT OR IGNORE INTO ratings (mod_id, user_id, score, created_at) VALUES (?,?,?,?)",
                (mod_id, users[username], score, iso(t - timedelta(days=rng.randint(0, 40)))),
            )

    for slug, username, body, ago in COMMENTS:
        mod_id = con.execute("SELECT id FROM mods WHERE slug = ?", (slug,)).fetchone()["id"]
        con.execute(
            "INSERT INTO comments (mod_id, user_id, body, created_at) VALUES (?,?,?,?)",
            (mod_id, users[username], body, iso(t - timedelta(days=ago, hours=ago * 2))),
        )

    for follower, following in FOLLOWS:
        con.execute(
            "INSERT OR IGNORE INTO follows (follower_id, following_id, created_at) VALUES (?,?,?)",
            (users[follower], users[following], iso(t - timedelta(days=20))),
        )


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            seed(con)
            con.commit()
            print("Seed data Modjack dibuat.")
    finally:
        con.close()


if __name__ == "__main__":
    init_db()
    con = connect()
    stats = site_stats(con)
    print("Database siap:", DB_PATH)
    for k, v in stats.items():
        print(f"  {k}: {v}")
    con.close()
