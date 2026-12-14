"""Komponen HTML dan layout untuk Modjack."""

import html
from datetime import datetime, timezone

# --------------------------------------------------------------------------
# Util
# --------------------------------------------------------------------------

def h(value):
    return html.escape("" if value is None else str(value), quote=True)


def fmt_int(n):
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        return "0"
    if n >= 1_000_000:
        s = f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return s.replace(".", ",") + " jt"
    if n >= 1_000:
        s = f"{n / 1_000:.1f}".rstrip("0").rstrip(".")
        return s.replace(".", ",") + " rb"
    return f"{n:,}".replace(",", ".")


def time_ago(value):
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    diff = datetime.now(timezone.utc) - dt
    seconds = max(0, int(diff.total_seconds()))
    if seconds < 60:
        return "baru saja"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} menit lalu"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} jam lalu"
    days = hours // 24
    if days < 7:
        return f"{days} hari lalu"
    if days < 30:
        return f"{days // 7} minggu lalu"
    if days < 365:
        return f"{days // 30} bulan lalu"
    return f"{days // 365} tahun lalu"


def date_label(value):
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return value
    bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni",
             "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
    return f"{dt.day} {bulan[dt.month - 1]} {dt.year}"


def initials(name):
    parts = [p for p in (name or "?").replace("_", " ").replace(".", " ").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[1][0]).upper()


# --------------------------------------------------------------------------
# Ikon
# --------------------------------------------------------------------------

ICONS = {
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 20h16"/>',
    "star": '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9Z"/>',
    "arrow-right": '<path d="M4 12h16"/><path d="m14 6 6 6-6 6"/>',
    "arrow-up-right": '<path d="M7 17 17 7"/><path d="M8 7h9v9"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-6.5 8-6.5S20 17 20 21"/>',
    "users": '<circle cx="9" cy="8" r="3.4"/><path d="M2.5 20c0-3.6 2.9-5.6 6.5-5.6s6.5 2 6.5 5.6"/><path d="M16 5.4a3.4 3.4 0 0 1 0 6.5"/><path d="M18 14.7c2.1.6 3.5 2.3 3.5 5.3"/>',
    "gamepad": '<path d="M7 8h10a5 5 0 0 1 4.9 6l-.4 1.7A2.5 2.5 0 0 1 17 17l-1.6-2H8.6L7 17a2.5 2.5 0 0 1-4.5-1.3L2.1 14A5 5 0 0 1 7 8Z"/><path d="M8 11v2"/><path d="M7 12h2"/><path d="M15.5 11.5h.01"/><path d="M17.5 13.5h.01"/>',
    "tag": '<path d="M3 12V4h8l10 10-8 8Z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
    "upload": '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 20h16"/>',
    "check": '<path d="m4 12 5 5L20 6"/>',
    "spark": '<path d="m12 2 1.7 6.3L20 10l-6.3 1.7L12 18l-1.7-6.3L4 10l6.3-1.7Z"/><path d="M19 16l.7 2.3L22 19l-2.3.7L19 22l-.7-2.3L16 19l2.3-.7Z"/>',
    "comment": '<path d="M21 12a8 8 0 0 1-8 8H4l2.3-3.2A8 8 0 1 1 21 12Z"/><path d="M8 11h8"/><path d="M8 14.5h5"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.5l3.5 2"/>',
    "folder": '<path d="M3 6h6l2 2h10v10H3Z"/>',
    "logout": '<path d="M9 4H4v16h5"/><path d="M14 8l4 4-4 4"/><path d="M8 12h10"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
    "edit": '<path d="M4 20h4L20 8l-4-4L4 16Z"/><path d="m14 6 4 4"/>',
    "trash": '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5Z"/><path d="m3 13 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 15-5-5L5 20"/>',
    "layout": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/><path d="M9 9v11"/>',
    "music": '<path d="M9 18V5l10-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
    "wrench": '<path d="M14.5 6.5a4 4 0 0 0 5 5L11 20a2.8 2.8 0 0 1-4-4Z"/><path d="m14.5 6.5 3-3 3 3-3 3"/>',
    "wheel": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/><path d="M12 3v6M12 15v6M3 12h6M15 12h6"/>',
    "target": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1"/>',
    "shield": '<path d="M12 3 5 6v5c0 4.5 3 7.7 7 10 4-2.3 7-5.5 7-10V6Z"/><path d="m9 12 2 2 4-4"/>',
    "chevron-down": '<path d="m6 9 6 6 6-6"/>',
    "external": '<path d="M14 4h6v6"/><path d="M20 4 10 14"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "bolt": '<path d="M13 2 4 14h6l-1 8 9-12h-6Z"/>',
}

CATEGORY_ICONS = {
    "gameplay": "gamepad", "senjata": "target", "kendaraan": "wheel",
    "tekstur": "image", "ui": "layout", "audio": "music",
    "karakter": "users", "total": "layers", "tools": "wrench",
}


def icon(name, cls="ico"):
    inner = ICONS.get(name, ICONS["spark"])
    return (
        f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{inner}</svg>'
    )


# --------------------------------------------------------------------------
# Potongan UI
# --------------------------------------------------------------------------

def avatar(name, color, size="md", username=None):
    cls = f"avatar avatar-{size}"
    box = f'<span class="{cls}" style="--av:{h(color or "#ff6a1f")}">{h(initials(name))}</span>'
    if username:
        return f'<a class="avatar-link" href="/u/{h(username)}" title="{h(name)}">{box}</a>'
    return box


def stars(avg, show_value=True, count=None):
    try:
        val = float(avg or 0)
    except (TypeError, ValueError):
        val = 0.0
    pct = max(0, min(100, val / 5 * 100))
    value = ""
    if show_value:
        if count is None:
            value = f'<span class="stars-value">{("%.1f" % val).replace(".", ",")}</span>'
        else:
            label = "belum ada rating" if not count else f'{("%.1f" % val).replace(".", ",")} · {count} rating'
            value = f'<span class="stars-value">{label}</span>'
    return (
        f'<span class="stars" style="--pct:{pct:.1f}%">'
        f'<span class="stars-base">★★★★★</span>'
        f'<span class="stars-fill">★★★★★</span></span>{value}'
    )


def avatar_link(user):
    return avatar(user["display_name"], user["avatar_color"], "sm", user["username"])


def author_chip(mod, size="sm"):
    return (
        f'<a class="author-chip" href="/u/{h(mod["author_name"])}">'
        f'{avatar(mod["author_display"], mod["author_color"], size)}'
        f'<span>{h(mod["author_display"])}</span></a>'
    )


def game_chip(mod):
    return (
        f'<a class="game-chip" href="/game/{h(mod["game_slug"])}" '
        f'style="--g:{h(mod["game_accent"])}">'
        f'<span class="game-dot"></span>{h(mod["game_name"])}</a>'
    )


def cover_art(mod, big=False):
    glyph = h(mod["game_glyph"] or mod["title"][:1])
    rating = ""
    if mod["rating_count"]:
        rating = (
            f'<span class="cover-badge">{icon("star", "ico ico-star ico-xs")} '
            f'{("%.1f" % mod["rating_avg"]).replace(".", ",")}</span>'
        )
    return f"""
    <div class="cover-art{' cover-art-big' if big else ''}"
         style="--ca:{h(mod['cover_a'])};--cb:{h(mod['cover_b'])}">
      <div class="cover-grid"></div>
      <span class="cover-glyph">{glyph}</span>
      <span class="cover-cat">{h(mod['cat_name'])}</span>
      {rating}
      <span class="cover-game" style="--g:{h(mod['game_accent'])}">
        <span class="game-dot"></span>{h(mod['game_name'])}
      </span>
    </div>"""


def mod_card(mod):
    return f"""
    <article class="mod-card">
      <a class="card-cover-link" href="/mods/{h(mod['slug'])}" aria-label="{h(mod['title'])}">
        {cover_art(mod)}
      </a>
      <div class="card-body">
        <h3 class="card-title"><a href="/mods/{h(mod['slug'])}">{h(mod['title'])}</a></h3>
        <p class="card-summary">{h(mod['summary'])}</p>
        <div class="card-meta">
          {author_chip(mod)}
          <span class="meta-dot">·</span>
          <span class="meta-item">{icon("download", "ico ico-xs")} {fmt_int(mod['downloads'])}</span>
          <span class="meta-item">{icon("comment", "ico ico-xs")} {mod['comment_count']}</span>
        </div>
      </div>
    </article>"""


def mod_row(mod, rank=None):
    rank_html = f'<span class="rank-num">{rank:02d}</span>' if rank else ""
    return f"""
    <a class="mod-row" href="/mods/{h(mod['slug'])}">
      {rank_html}
      <span class="row-thumb" style="--ca:{h(mod['cover_a'])};--cb:{h(mod['cover_b'])}">
        <span>{h(mod['game_glyph'])}</span>
      </span>
      <span class="row-main">
        <span class="row-title">{h(mod['title'])}</span>
        <span class="row-sub">{h(mod['game_name'])} · {h(mod['cat_name'])}</span>
      </span>
      <span class="row-stats">
        <span class="row-rating">{icon("star", "ico ico-star ico-xs")} {("%.1f" % (mod['rating_avg'] or 0)).replace(".", ",")}</span>
        <span class="row-dl">{fmt_int(mod['downloads'])} unduhan</span>
      </span>
    </a>"""


def modder_card(user, stats=None):
    stats = stats or {}
    score = stats.get("avg_score")
    score_html = (f'{("%.1f" % score).replace(".", ",")} ★' if score else "—")
    return f"""
    <a class="modder-card" href="/u/{h(user['username'])}">
      {avatar(user['display_name'], user['avatar_color'], 'lg')}
      <span class="modder-main">
        <strong>{h(user['display_name'])}</strong>
        <span class="modder-handle">@{h(user['username'])}</span>
        <span class="modder-bio">{h((user['bio'] or '')[:90])}</span>
      </span>
      <span class="modder-stats">
        <span><b>{fmt_int(stats.get('downloads', 0))}</b> unduhan</span>
        <span><b>{stats.get('mods', 0)}</b> mod</span>
        <span><b>{fmt_int(stats.get('followers', 0))}</b> pengikut</span>
        <span class="modder-score">{score_html}</span>
      </span>
    </a>"""


def empty_state(title, text, action=None, action_href=None):
    btn = ""
    if action and action_href:
        btn = f'<a class="btn btn-ghost" href="{h(action_href)}">{h(action)}</a>'
    return f"""
    <div class="empty-state">
      <span class="empty-mark">{icon("spark", "ico")}</span>
      <h3>{h(title)}</h3>
      <p>{h(text)}</p>
      {btn}
    </div>"""


def flash_html(flash):
    if not flash:
        return ""
    message, kind = flash
    icon_name = "check" if kind == "ok" else "bolt"
    return f"""
    <div class="flash flash-{h(kind)}" role="status" data-flash>
      {icon(icon_name, "ico ico-sm")}
      <span>{h(message)}</span>
      <button type="button" class="flash-close" data-flash-close aria-label="Tutup">&times;</button>
    </div>"""


# --------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------

def layout(title, body, ctx, active="", description=None, body_class=""):
    user = ctx.get("user")
    flash = ctx.get("flash")
    page_title = f"{title} · Modjack" if title else "Modjack — komunitas modder"
    desc = description or (
        "Modjack adalah rumah bagi modder game: unggah karya, temukan mod baru, "
        "beri rating, dan bangun reputasi di komunitas."
    )

    def nav_link(href, label, key, extra=""):
        cls = "nav-link is-active" if active == key else "nav-link"
        return f'<a class="{cls}" href="{href}">{label}{extra}</a>'

    if user:
        auth_area = f"""
        <a class="btn btn-primary btn-sm" href="/mods/new">{icon("upload", "ico ico-sm")} Unggah</a>
        <a class="user-menu" href="/dashboard" title="Dashboard">
          {avatar(user['display_name'], user['avatar_color'], 'sm')}
        </a>
        """
    else:
        auth_area = f"""
        <a class="btn btn-ghost btn-sm" href="/login">Masuk</a>
        <a class="btn btn-primary btn-sm" href="/register">Daftar</a>
        """

    search_value = h(ctx.get("q", ""))
    html_doc = f"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{h(page_title)}</title>
  <meta name="description" content="{h(desc)}">
  <meta name="theme-color" content="#0a0b0d">
  <link rel="icon" href="data:image/svg+xml,{h('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#ff6a1f"/><text x="32" y="45" font-family="monospace" font-size="38" font-weight="bold" text-anchor="middle" fill="#0a0b0d">M</text></svg>')}">
  <link rel="stylesheet" href="/static/style.css">
</head>
<body class="{h(body_class)}">
  <a class="skip-link" href="#main">Lewati ke konten</a>
  <header class="site-header">
    <div class="wrap header-inner">
      <a class="brand" href="/" aria-label="Modjack beranda">MOD<span class="brand-slash">/</span>JACK</a>
      <nav class="main-nav" aria-label="Navigasi utama">
        {nav_link("/mods", "Jelajah", "mods")}
        {nav_link("/games", "Game", "games")}
        {nav_link("/modders", "Modder", "modders")}
      </nav>
      <form class="header-search" action="/mods" method="get" role="search">
        {icon("search", "ico ico-sm search-ico")}
        <input type="search" name="q" value="{search_value}" placeholder="Cari mod, game, modder..." aria-label="Cari mod">
      </form>
      <div class="header-actions">{auth_area}</div>
    </div>
  </header>
  <main id="main">
    {body}
  </main>
  <footer class="site-footer">
    <div class="wrap footer-inner">
      <div class="footer-brand">
        <a class="brand" href="/">MOD<span class="brand-slash">/</span>JACK</a>
        <p>Rumah untuk orang-orang yang membongkar game<br>dan menyusunnya kembali jadi lebih baik.</p>
        <span class="footer-note">Dibangun dengan Python standard library.</span>
      </div>
      <div class="footer-cols">
        <div>
          <h4>Jelajah</h4>
          <a href="/mods">Semua mod</a>
          <a href="/mods?sort=baru">Baru dirilis</a>
          <a href="/games">Daftar game</a>
          <a href="/modders">Modder teratas</a>
        </div>
        <div>
          <h4>Komunitas</h4>
          <a href="/register">Buat akun</a>
          <a href="/mods/new">Unggah mod</a>
          <a href="/login">Masuk</a>
          <a href="/tentang">Tentang Modjack</a>
        </div>
        <div>
          <h4>Akun demo</h4>
          <span class="footer-mono">demo@modjack.id</span>
          <span class="footer-mono">modjack123</span>
          <a href="/login">Coba sekarang →</a>
        </div>
      </div>
    </div>
    <div class="wrap footer-bottom">
      <span>© 2026 Modjack. Dibuat untuk komunitas modder.</span>
      <span class="footer-mono">v1.0 · tanpa framework, tanpa iklan</span>
    </div>
  </footer>
  {flash_html(flash)}
  <script src="/static/app.js" defer></script>
</body>
</html>"""
    return html_doc


def page_head(eyebrow, title, lead=None, actions=""):
    lead_html = f'<p class="page-lead">{h(lead)}</p>' if lead else ""
    return f"""
    <header class="page-head">
      <div>
        <span class="eyebrow">{h(eyebrow)}</span>
        <h1 class="page-title">{title}</h1>
        {lead_html}
      </div>
      {f'<div class="page-actions">{actions}</div>' if actions else ''}
    </header>"""


def rich_text(text):
    """Render teks polos jadi paragraf + bullet list, tetap di-escape."""
    blocks = []
    current_list = []

    def flush_list():
        if current_list:
            items = "".join(f"<li>{item}</li>" for item in current_list)
            blocks.append(f"<ul>{items}</ul>")
            current_list.clear()

    for raw in (text or "").split("\n"):
        line = raw.strip()
        if not line:
            flush_list()
            continue
        if line.startswith("- "):
            item = line[2:]
            item = _strong(item)
            current_list.append(item)
        else:
            flush_list()
            blocks.append(f"<p>{_strong(line)}</p>")
    flush_list()
    return "\n".join(blocks)


def _strong(text):
    escaped = h(text)
    # **teks** -> <strong>
    out = []
    parts = escaped.split("**")
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append(f"<strong>{part}</strong>")
        else:
            out.append(part)
    return "".join(out)
