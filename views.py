"""Halaman-halaman Modjack."""

import urllib.parse

from components import (
    h, fmt_int, time_ago, date_label, icon, avatar, stars, author_chip,
    cover_art, mod_card, mod_row, modder_card, empty_state, layout, page_head,
    rich_text, initials,
)
from db import (
    MOD_SELECT, fetch_mod, fetch_mods, fetch_user, top_modders, user_stats,
    site_stats, fetch_user_by_id,
)

SORT_OPTIONS = {
    "populer": ("Paling populer", "m.downloads DESC"),
    "baru": ("Terbaru", "m.created_at DESC"),
    "rating": ("Rating tertinggi", "COALESCE(rating_avg, 0) DESC, rating_count DESC"),
    "nama": ("Nama A–Z", "m.title COLLATE NOCASE ASC"),
}


def csrf_field(ctx):
    return f'<input type="hidden" name="csrf" value="{h(ctx["csrf"])}">'


def flash_from(ctx):
    return ctx.get("flash")


# --------------------------------------------------------------------------
# Data bantu
# --------------------------------------------------------------------------

def all_games(con):
    return con.execute(
        """
        SELECT g.*,
               (SELECT COUNT(*) FROM mods m WHERE m.game_id = g.id) AS mod_count,
               (SELECT COALESCE(SUM(m.downloads), 0) FROM mods m WHERE m.game_id = g.id) AS downloads
        FROM games g ORDER BY g.name COLLATE NOCASE
        """
    ).fetchall()


def all_categories(con):
    return con.execute(
        """
        SELECT c.*, (SELECT COUNT(*) FROM mods m WHERE m.category_id = c.id) AS mod_count
        FROM categories c ORDER BY c.name COLLATE NOCASE
        """
    ).fetchall()


def is_following(con, follower_id, following_id):
    if not follower_id:
        return False
    return con.execute(
        "SELECT 1 FROM follows WHERE follower_id = ? AND following_id = ?",
        (follower_id, following_id),
    ).fetchone() is not None


def qurl(path="/mods", **params):
    clean = {k: v for k, v in params.items() if v not in (None, "", "populer")}
    qs = urllib.parse.urlencode(clean)
    return path + (f"?{qs}" if qs else "")


# --------------------------------------------------------------------------
# Beranda
# --------------------------------------------------------------------------

def home(con, ctx):
    stats = site_stats(con)
    featured = fetch_mods(con, "WHERE m.featured = 1", (), "m.downloads DESC", 3)
    trending = fetch_mods(con, "", (), "m.downloads DESC", 5)
    fresh = fetch_mods(con, "", (), "m.created_at DESC", 3)
    modders = top_modders(con, 5)
    games = all_games(con)

    hero_mod = featured[0] if featured else (trending[0] if trending else None)
    hero_visual = ""
    if hero_mod:
        hero_visual = f"""
        <div class="hero-visual">
          <div class="hero-glow"></div>
          <a class="hero-card" href="/mods/{h(hero_mod['slug'])}">
            {cover_art(hero_mod, big=True)}
            <div class="hero-card-body">
              <span class="eyebrow">Pilihan editor</span>
              <h3>{h(hero_mod['title'])}</h3>
              <div class="hero-card-meta">
                <span>{icon("star", "ico ico-star ico-xs")} {("%.1f" % (hero_mod['rating_avg'] or 0)).replace(".", ",")}</span>
                <span>{icon("download", "ico ico-xs")} {fmt_int(hero_mod['downloads'])}</span>
                <span>{h(hero_mod['game_name'])}</span>
              </div>
            </div>
          </a>
          <div class="hero-float hero-float-a">
            <span class="float-k">MOD</span>
            <strong>{fmt_int(stats['mods'])}</strong>
            <span class="float-s">siap dipasang</span>
          </div>
          <div class="hero-float hero-float-b">
            <span class="float-k">UNDUHAN</span>
            <strong>{fmt_int(stats['downloads'])}</strong>
            <span class="float-s">dan terus naik</span>
          </div>
        </div>"""

    featured_cards = "".join(mod_card(m) for m in featured) or empty_state(
        "Belum ada mod pilihan", "Jadilah yang pertama mengunggah karya ke Modjack.", "Unggah mod", "/mods/new"
    )
    fresh_cards = "".join(mod_card(m) for m in fresh) or ""

    trending_rows = "".join(
        mod_row(m, rank=i + 1) for i, m in enumerate(trending)
    )

    podium = ""
    for i, modder in enumerate(modders):
        stats_u = {
            "downloads": modder["downloads"],
            "mods": modder["mod_count"],
            "followers": modder["followers"],
            "avg_score": modder["avg_score"],
        }
        podium += f"""
        <a class="leader-row" href="/u/{h(modder['username'])}">
          <span class="leader-rank">{i + 1:02d}</span>
          {avatar(modder['display_name'], modder['avatar_color'], 'sm')}
          <span class="leader-main">
            <strong>{h(modder['display_name'])}</strong>
            <span>@{h(modder['username'])}</span>
          </span>
          <span class="leader-score">
            {("%.1f" % modder['avg_score']).replace(".", ",") if modder['avg_score'] else "—"} ★
          </span>
        </a>"""

    game_tiles = ""
    for g in games:
        game_tiles += f"""
        <a class="game-tile" href="/game/{h(g['slug'])}" style="--g:{h(g['accent'])}">
          <span class="game-glyph">{h(g['glyph'])}</span>
          <span class="game-tile-main">
            <strong>{h(g['name'])}</strong>
            <span>{g['mod_count']} mod · {fmt_int(g['downloads'])} unduhan</span>
          </span>
          {icon("arrow-up-right", "ico ico-sm")}
        </a>"""

    body = f"""
    <section class="hero">
      <div class="hero-grid-bg"></div>
      <div class="wrap hero-inner">
        <div class="hero-copy">
          <span class="eyebrow"><span class="live-dot"></span> Komunitas modder · {fmt_int(stats['modders'])} anggota</span>
          <h1>Bongkar game.<br>Bangun ulang.<br><span class="accent-text">Bagikan ke semua.</span></h1>
          <p class="hero-lead">Modjack adalah rumah bagi orang-orang yang menganggap file game adalah titik awal, bukan akhir. Temukan mod, beri rating, dan bikin reputasi dari karya yang benar-benar kamu banggakan.</p>
          <div class="hero-actions">
            <a class="btn btn-primary" href="/mods">{icon("spark", "ico ico-sm")} Jelajahi mod</a>
            <a class="btn btn-outline" href="/mods/new">{icon("upload", "ico ico-sm")} Unggah karya</a>
          </div>
          <div class="hero-stats">
            <div><strong>{fmt_int(stats['mods'])}</strong><span>mod terbit</span></div>
            <div><strong>{fmt_int(stats['downloads'])}</strong><span>unduhan</span></div>
            <div><strong>{fmt_int(stats['games'])}</strong><span>game</span></div>
            <div><strong>{fmt_int(stats['ratings'] + stats['comments'])}</strong><span>ulasan</span></div>
          </div>
        </div>
        {hero_visual}
      </div>
    </section>

    <section class="section wrap">
      <div class="section-head">
        <div>
          <span class="eyebrow">Kurasi minggu ini</span>
          <h2>Pilihan editor</h2>
        </div>
        <a class="text-link" href="/mods">Semua mod {icon("arrow-right", "ico ico-sm")}</a>
      </div>
      <div class="mod-grid">{featured_cards}</div>
    </section>

    <section class="section wrap">
      <div class="split">
        <div class="panel trending-panel">
          <div class="panel-head">
            <div>
              <span class="eyebrow">Unduhan terbanyak</span>
              <h2>Sedang naik</h2>
            </div>
            <a class="text-link" href="/mods?sort=populer">Lihat semua {icon("arrow-right", "ico ico-sm")}</a>
          </div>
          <div class="mod-rows">{trending_rows}</div>
        </div>
        <div class="panel leaderboard">
          <div class="panel-head">
            <div>
              <span class="eyebrow">Reputasi komunitas</span>
              <h2>Modder teratas</h2>
            </div>
          </div>
          <div class="leader-rows">{podium}</div>
          <a class="text-link leader-more" href="/modders">Papan peringkat lengkap {icon("arrow-right", "ico ico-sm")}</a>
        </div>
      </div>
    </section>

    <section class="section wrap">
      <div class="section-head">
        <div>
          <span class="eyebrow">Baru mendarat</span>
          <h2>Rilisan terbaru</h2>
        </div>
        <a class="text-link" href="/mods?sort=baru">Urutkan terbaru {icon("arrow-right", "ico ico-sm")}</a>
      </div>
      <div class="mod-grid">{fresh_cards}</div>
    </section>

    <section class="section wrap">
      <div class="section-head">
        <div>
          <span class="eyebrow">Pilih medan tempur</span>
          <h2>Jelajahi game</h2>
        </div>
        <a class="text-link" href="/games">Semua game {icon("arrow-right", "ico ico-sm")}</a>
      </div>
      <div class="game-grid">{game_tiles}</div>
    </section>

    <section class="section wrap">
      <div class="cta-band">
        <div class="cta-grid"></div>
        <div class="cta-copy">
          <span class="eyebrow">Folder-mu penuh file .zip?</span>
          <h2>Mod yang tidak dibagikan<br>hanya jadi file di hard disk.</h2>
          <p>Buat halaman mod, tulis changelog, dan biarkan komunitas yang menilai. Gratis, tanpa iklan, tanpa algoritma yang menyembunyikan karyamu.</p>
          <div class="hero-actions">
            <a class="btn btn-primary" href="/mods/new">{icon("upload", "ico ico-sm")} Mulai unggah</a>
            <a class="btn btn-outline" href="/register">Buat akun</a>
          </div>
        </div>
        <div class="cta-stat">
          <strong>{fmt_int(stats['downloads'])}</strong>
          <span>unduhan telah dibagikan<br>oleh komunitas Modjack</span>
        </div>
      </div>
    </section>
    """
    return layout("Beranda", body, ctx, active="home")


# --------------------------------------------------------------------------
# Katalog
# --------------------------------------------------------------------------

def catalog(con, ctx, q="", game="", cat="", sort="populer"):
    q = (q or "").strip()
    if sort not in SORT_OPTIONS:
        sort = "populer"
    where = ["1 = 1"]
    params = []
    if q:
        like = f"%{q}%"
        where.append(
            "(m.title LIKE ? OR m.summary LIKE ? OR m.tags LIKE ? "
            "OR u.username LIKE ? OR u.display_name LIKE ? OR g.name LIKE ?)"
        )
        params.extend([like] * 6)
    if game:
        where.append("g.slug = ?")
        params.append(game)
    if cat:
        where.append("c.slug = ?")
        params.append(cat)

    order = SORT_OPTIONS[sort][1]
    mods = fetch_mods(con, "WHERE " + " AND ".join(where), tuple(params), order, 60)

    categories = all_categories(con)
    games = all_games(con)
    current_game = next((g for g in games if g["slug"] == game), None)

    chips = f'<a class="filter-chip{" is-active" if not cat else ""}" href="{qurl(q=q, game=game, sort=sort)}">Semua kategori</a>'
    for c in categories:
        active = " is-active" if c["slug"] == cat else ""
        chips += (
            f'<a class="filter-chip{active}" href="{qurl(q=q, game=game, cat=c["slug"], sort=sort)}">'
            f'{h(c["name"])} <span>{c["mod_count"]}</span></a>'
        )

    game_options = '<option value="">Semua game</option>'
    for g in games:
        selected = " selected" if g["slug"] == game else ""
        game_options += f'<option value="{h(g["slug"])}"{selected}>{h(g["name"])}</option>'

    sort_options = "".join(
        f'<option value="{k}"{" selected" if k == sort else ""}>{h(v[0])}</option>'
        for k, v in SORT_OPTIONS.items()
    )

    result_label = f'{len(mods)} mod' if mods else "Tidak ada hasil"
    if q:
        result_label += f' untuk "{q}"'

    cards = "".join(mod_card(m) for m in mods)
    if not mods:
        cards = empty_state(
            "Belum ada yang cocok",
            "Coba kata kunci lain, ganti game, atau mulai unggah mod pertamamu.",
            "Unggah mod", "/mods/new",
        )

    context_bits = ""
    if current_game:
        context_bits = f"""
        <div class="catalog-context" style="--g:{h(current_game['accent'])}">
          <span class="game-glyph small">{h(current_game['glyph'])}</span>
          <span>Menampilkan mod untuk <strong>{h(current_game['name'])}</strong></span>
          <a class="text-link" href="/game/{h(current_game['slug'])}">Halaman game {icon("arrow-right", "ico ico-xs")}</a>
        </div>"""

    body = f"""
    <div class="wrap page">
      {page_head(
        "Katalog mod",
        "Jelajahi <span class='accent-text'>ribuan cara</span> untuk mengubah game",
        "Filter berdasarkan game, kategori, atau cari langsung nama mod dan modder.",
        f'<a class="btn btn-primary" href="/mods/new">{icon("upload", "ico ico-sm")} Unggah mod</a>'
      )}
      {context_bits}
      <div class="catalog-toolbar">
        <form class="catalog-search" action="/mods" method="get" role="search">
          {icon("search", "ico ico-sm search-ico")}
          <input type="search" name="q" value="{h(q)}" placeholder="Cari mod, tag, atau modder...">
          {f'<input type="hidden" name="game" value="{h(game)}">' if game else ''}
          {f'<input type="hidden" name="cat" value="{h(cat)}">' if cat else ''}
          <input type="hidden" name="sort" value="{h(sort)}">
          <button class="btn btn-primary btn-sm" type="submit">Cari</button>
        </form>
        <form class="catalog-selects" action="/mods" method="get" data-autosubmit>
          <input type="hidden" name="q" value="{h(q)}">
          <input type="hidden" name="cat" value="{h(cat)}">
          <label class="select-wrap">
            {icon("gamepad", "ico ico-sm")}
            <select name="game" aria-label="Filter game">{game_options}</select>
          </label>
          <label class="select-wrap">
            {icon("bolt", "ico ico-sm")}
            <select name="sort" aria-label="Urutkan">{sort_options}</select>
          </label>
          <noscript><button class="btn btn-ghost btn-sm" type="submit">Terapkan</button></noscript>
        </form>
      </div>
      <div class="filter-chips">{chips}</div>
      <div class="catalog-meta">
        <span>{result_label}</span>
        <span class="catalog-sort-note">{h(SORT_OPTIONS[sort][0])}</span>
      </div>
      <div class="mod-grid">{cards}</div>
    </div>
    """
    return layout("Jelajahi mod", body, ctx, active="mods", description="Katalog mod komunitas Modjack: cari berdasarkan game, kategori, rating, dan popularitas.", body_class="page-catalog")


# --------------------------------------------------------------------------
# Detail mod
# --------------------------------------------------------------------------

def mod_detail(con, ctx, slug):
    mod = fetch_mod(con, slug)
    if not mod:
        return None
    user = ctx.get("user")

    versions = con.execute(
        "SELECT * FROM versions WHERE mod_id = ? ORDER BY created_at DESC, id DESC",
        (mod["id"],),
    ).fetchall()
    comments = con.execute(
        """
        SELECT c.*, u.username, u.display_name, u.avatar_color
        FROM comments c JOIN users u ON u.id = c.user_id
        WHERE c.mod_id = ? ORDER BY c.created_at DESC
        """,
        (mod["id"],),
    ).fetchall()

    user_rating = None
    follow_state = False
    if user:
        row = con.execute(
            "SELECT score FROM ratings WHERE mod_id = ? AND user_id = ?",
            (mod["id"], user["id"]),
        ).fetchone()
        user_rating = row["score"] if row else None
        follow_state = is_following(con, user["id"], mod["author_id"])

    author = fetch_user_by_id(con, mod["author_id"])
    author_stats = user_stats(con, mod["author_id"])

    latest = versions[0] if versions else None

    download_box = ""
    if latest:
        download_box = f"""
        <div class="download-box">
          <div class="download-top">
            <span class="eyebrow">Unduh versi terbaru</span>
            <span class="version-pill">v{h(latest['version'])}</span>
          </div>
          <a class="btn btn-primary btn-block btn-lg" href="/download/{latest['id']}">
            {icon("download", "ico")} Unduh mod
          </a>
          <div class="download-meta">
            <span>{icon("folder", "ico ico-xs")} {fmt_int(latest['size_kb'])} KB</span>
            <span>{icon("download", "ico ico-xs")} {fmt_int(mod['downloads'])} total</span>
            <span>{icon("clock", "ico ico-xs")} {time_ago(latest['created_at'])}</span>
          </div>
          <p class="download-note">Tanpa login. File contoh demo dibuat otomatis.</p>
        </div>"""
    else:
        download_box = '<div class="download-box"><p class="muted">Belum ada file untuk mod ini.</p></div>'

    version_rows = ""
    for i, v in enumerate(versions):
        version_rows += f"""
        <details class="version-item"{" open" if i == 0 else ""}>
          <summary>
            <span class="version-tag">v{h(v['version'])}</span>
            <span class="version-date">{date_label(v['created_at'])}</span>
            <span class="version-size">{fmt_int(v['size_kb'])} KB</span>
            <span class="version-dl">{icon("download", "ico ico-xs")} {fmt_int(v['downloads'])}</span>
            {icon("chevron-down", "ico ico-sm version-chev")}
          </summary>
          <div class="version-body">
            {rich_text(v['changelog']) or '<p class="muted">Tidak ada catatan perubahan.</p>'}
            <a class="text-link" href="/download/{v['id']}">{icon("download", "ico ico-xs")} Unduh versi ini</a>
          </div>
        </details>"""

    comment_items = ""
    for c in comments:
        can_delete = user and (user["id"] == c["user_id"] or user["id"] == mod["author_id"])
        delete_form = ""
        if can_delete:
            delete_form = f"""
            <form method="post" action="/comments/{c['id']}/delete" class="inline-form"
                  onsubmit="return confirm('Hapus komentar ini?')">
              {csrf_field(ctx)}
              <button class="icon-btn" type="submit" title="Hapus komentar">{icon("trash", "ico ico-xs")}</button>
            </form>"""
        comment_items += f"""
        <li class="comment">
          {avatar(c['display_name'], c['avatar_color'], 'sm', c['username'])}
          <div class="comment-main">
            <div class="comment-head">
              <a class="comment-author" href="/u/{h(c['username'])}">{h(c['display_name'])}</a>
              <span class="comment-handle">@{h(c['username'])}</span>
              <span class="comment-time">{time_ago(c['created_at'])}</span>
              {delete_form}
            </div>
            <p class="comment-body">{h(c['body']).replace(chr(10), '<br>')}</p>
          </div>
        </li>"""

    if not comments:
        comment_items = '<li class="comment-empty">Belum ada komentar. Jadi yang pertama berpendapat.</li>'

    if user:
        if user["id"] == mod["author_id"]:
            comment_form = '<p class="login-hint">Ini modmu sendiri. Kamu tidak bisa memberi rating, tapi tetap bisa ikut berdiskusi di komentar.</p>'
        else:
            comment_form = ""
        comment_form += f"""
        <form class="comment-form" method="post" action="/mods/{h(mod['slug'])}/comment">
          {csrf_field(ctx)}
          {avatar(user['display_name'], user['avatar_color'], 'sm')}
          <div class="comment-input">
            <textarea name="body" rows="3" maxlength="1000" required
                      placeholder="Bagikan pengalamanmu dengan mod ini..."></textarea>
            <div class="comment-actions">
              <span class="char-hint">Maks. 1000 karakter</span>
              <button class="btn btn-primary btn-sm" type="submit">Kirim komentar</button>
            </div>
          </div>
        </form>"""
    else:
        comment_form = f"""
        <div class="login-hint panel-quiet">
          {icon("user", "ico ico-sm")}
          <span><a href="/login?next=/mods/{h(mod['slug'])}">Masuk</a> atau <a href="/register">buat akun</a> untuk ikut berdiskusi.</span>
        </div>"""

    if user and user["id"] != mod["author_id"]:
        star_inputs = ""
        for value in range(5, 0, -1):
            checked_attr = " checked" if user_rating == value else ""
            star_inputs += (
                f'<input type="radio" id="score-{value}" name="score" value="{value}"{checked_attr}>'
                f'<label for="score-{value}" title="{value} bintang">★</label>'
            )
        rating_label = (
            f'<p class="rating-mine">Rating kamu: <strong>{user_rating}/5</strong></p>'
            if user_rating else '<p class="rating-mine">Belum kamu nilai.</p>'
        )
        rating_form = f"""
        <form class="rating-form" method="post" action="/mods/{h(mod['slug'])}/rate">
          {csrf_field(ctx)}
          <div class="star-input" role="radiogroup" aria-label="Beri rating">{star_inputs}</div>
          {rating_label}
          <button class="btn btn-outline btn-sm btn-block" type="submit">Simpan rating</button>
        </form>"""
    elif not user:
        rating_form = f"""
        <p class="muted small"><a class="text-link" href="/login?next=/mods/{h(mod['slug'])}">Masuk</a> untuk memberi rating.</p>"""
    else:
        rating_form = '<p class="muted small">Mod sendiri tidak bisa dinilai.</p>'

    follow_button = ""
    if user and user["id"] != author["id"]:
        follow_button = f"""
        <form method="post" action="/u/{h(author['username'])}/follow">
          {csrf_field(ctx)}
          <button class="btn {"btn-outline" if follow_state else "btn-primary"} btn-sm btn-block" type="submit">
            {icon("check" if follow_state else "plus", "ico ico-xs")}
            {"Mengikuti" if follow_state else "Ikuti modder"}
          </button>
        </form>"""
    elif not user:
        follow_button = f'<a class="btn btn-outline btn-sm btn-block" href="/login?next=/u/{h(author["username"])}">Masuk untuk mengikuti</a>'

    body = f"""
    <div class="wrap page detail-page">
      <nav class="breadcrumbs" aria-label="Breadcrumb">
        <a href="/">Beranda</a>{icon("arrow-right", "ico ico-xs")}
        <a href="/mods">Mod</a>{icon("arrow-right", "ico ico-xs")}
        <a href="/mods?game={h(mod['game_slug'])}">{h(mod['game_name'])}</a>{icon("arrow-right", "ico ico-xs")}
        <span>{h(mod['title'])}</span>
      </nav>

      <header class="detail-head">
        <div class="detail-title">
          <div class="detail-chips">
            {game_chip_link(mod)}
            <a class="chip" href="/mods?cat={h(mod['cat_slug'])}">{h(mod['cat_name'])}</a>
            <span class="chip chip-ghost">v{h(latest['version']) if latest else '—'}</span>
          </div>
          <h1>{h(mod['title'])}</h1>
          <p class="detail-summary">{h(mod['summary'])}</p>
          <div class="detail-meta">
            {author_chip(mod, 'sm')}
            <span class="meta-dot">·</span>
            <span>{icon("clock", "ico ico-xs")} diperbarui {time_ago(mod['latest_at'] or mod['updated_at'])}</span>
            <span class="meta-dot">·</span>
            <span>{icon("comment", "ico ico-xs")} {len(comments)} komentar</span>
          </div>
        </div>
        <div class="detail-score">
          <strong>{(("%.1f" % mod['rating_avg']).replace(".", ",")) if mod['rating_avg'] else "—"}</strong>
          {stars(mod['rating_avg'], show_value=False)}
          <span>{mod['rating_count']} rating</span>
        </div>
      </header>

      <div class="detail-grid">
        <div class="detail-main">
          {cover_art(mod, big=True)}

          <section class="detail-section">
            <h2>Tentang mod ini</h2>
            <div class="prose">{rich_text(mod['description'])}</div>
            <div class="tag-row">
              {''.join(f'<a class="tag" href="/mods?q={urllib.parse.quote(t.strip())}">#{h(t.strip())}</a>' for t in mod['tags'].split(',') if t.strip())}
            </div>
          </section>

          <section class="detail-section">
            <div class="section-head compact">
              <h2>Versi &amp; changelog <span class="count-badge">{len(versions)}</span></h2>
              <span class="muted small">Terbaru: {h(latest['version']) if latest else '—'}</span>
            </div>
            <div class="version-list">{version_rows}</div>
          </section>

          <section class="detail-section" id="komentar">
            <div class="section-head compact">
              <h2>Diskusi <span class="count-badge">{len(comments)}</span></h2>
            </div>
            {comment_form}
            <ul class="comment-list">{comment_items}</ul>
          </section>
        </div>

        <aside class="detail-side">
          {download_box}

          <div class="side-card">
            <span class="eyebrow">Rating komunitas</span>
            <div class="rating-summary">
              <strong>{(("%.1f" % mod['rating_avg']).replace(".", ",")) if mod['rating_avg'] else "—"}</strong>
              <div>
                {stars(mod['rating_avg'], show_value=False)}
                <span class="muted small">{mod['rating_count']} orang menilai</span>
              </div>
            </div>
            {rating_form}
          </div>

          <div class="side-card author-box">
            <span class="eyebrow">Tentang modder</span>
            <a class="author-box-head" href="/u/{h(author['username'])}">
              {avatar(author['display_name'], author['avatar_color'], 'md')}
              <span>
                <strong>{h(author['display_name'])}</strong>
                <span class="modder-handle">@{h(author['username'])}</span>
              </span>
            </a>
            <p class="author-box-bio">{h((author['bio'] or '')[:140])}</p>
            <div class="author-box-stats">
              <span><b>{author_stats['mods']}</b> mod</span>
              <span><b>{fmt_int(author_stats['downloads'])}</b> unduhan</span>
              <span><b>{fmt_int(author_stats['followers'])}</b> pengikut</span>
            </div>
            {follow_button}
          </div>

          <div class="side-card">
            <span class="eyebrow">Detail</span>
            <dl class="detail-list">
              <div><dt>Game</dt><dd><a href="/game/{h(mod['game_slug'])}">{h(mod['game_name'])}</a></dd></div>
              <div><dt>Kategori</dt><dd><a href="/mods?cat={h(mod['cat_slug'])}">{h(mod['cat_name'])}</a></dd></div>
              <div><dt>Lisensi</dt><dd>{h(mod['license'])}</dd></div>
              <div><dt>Versi</dt><dd>{h(latest['version']) if latest else '—'}</dd></div>
              <div><dt>Ukuran</dt><dd>{fmt_int(latest['size_kb']) if latest else '—'} KB</dd></div>
              <div><dt>Diunggah</dt><dd>{date_label(mod['created_at'])}</dd></div>
              <div><dt>Diperbarui</dt><dd>{date_label(mod['latest_at'] or mod['updated_at'])}</dd></div>
            </dl>
            {mod_owner_actions(ctx, mod)}
          </div>
        </aside>
      </div>
    </div>
    """
    return layout(mod["title"], body, ctx, active="mods", description=mod["summary"])


def game_chip_link(mod):
    return (
        f'<a class="game-chip" href="/game/{h(mod["game_slug"])}" style="--g:{h(mod["game_accent"])}">'
        f'<span class="game-dot"></span>{h(mod["game_name"])}</a>'
    )


def mod_owner_actions(ctx, mod):
    user = ctx.get("user")
    if not user or user["id"] != mod["author_id"]:
        return ""
    return f"""
    <div class="owner-actions">
      <a class="btn btn-outline btn-sm btn-block" href="/mods/{h(mod['slug'])}/edit">{icon("edit", "ico ico-xs")} Kelola mod</a>
    </div>"""


# --------------------------------------------------------------------------
# Form mod (baru / edit)
# --------------------------------------------------------------------------

def mod_form(con, ctx, mod=None, values=None, errors=None, edit=False):
    games = all_games(con)
    categories = all_categories(con)
    values = values or {}
    errors = errors or []

    def val(key, default=""):
        if key in values:
            return values.get(key, "")
        if mod:
            mapping = {"game": "game_slug", "cat": "cat_slug", "version": "latest_version"}
            source = mapping.get(key, key)
            if source in mod.keys():
                return mod[source] if mod[source] is not None else default
        return default

    game_options = '<option value="">Pilih game</option>'
    for g in games:
        selected = " selected" if str(g["slug"]) == str(val("game", "")) else ""
        game_options += f'<option value="{h(g["slug"])}"{selected}>{h(g["name"])}</option>'

    cat_options = '<option value="">Pilih kategori</option>'
    for c in categories:
        selected = " selected" if str(c["slug"]) == str(val("cat", "")) else ""
        cat_options += f'<option value="{h(c["slug"])}"{selected}>{h(c["name"])}</option>'

    version_rows = ""
    if edit and mod:
        versions = con.execute(
            "SELECT * FROM versions WHERE mod_id = ? ORDER BY created_at DESC",
            (mod["id"],),
        ).fetchall()
        version_rows = f"""
        <div class="side-card">
          <span class="eyebrow">Riwayat versi</span>
          <ul class="mini-versions">
            {''.join(f'<li><span>v{h(v["version"])}</span><span class="muted">{date_label(v["created_at"])}</span></li>' for v in versions)}
          </ul>
          <p class="muted small">Isi kolom versi baru di bawah untuk merilis pembaruan.</p>
          <form method="post" action="/mods/{h(mod['slug'])}/delete" class="danger-zone"
                onsubmit="return confirm('Hapus mod ini beserta semua versi, rating, dan komentarnya? Tindakan ini tidak bisa dibatalkan.')">
            {csrf_field(ctx)}
            <button class="btn btn-danger btn-sm btn-block" type="submit">{icon("trash", "ico ico-xs")} Hapus mod</button>
          </form>
        </div>"""

    error_html = ""
    if errors:
        items = "".join(f"<li>{h(e)}</li>" for e in errors)
        error_html = f'<div class="form-errors">{icon("bolt", "ico ico-sm")}<ul>{items}</ul></div>'

    action = f"/mods/{h(mod['slug'])}/edit" if edit else "/mods/new"
    title = "Kelola mod" if edit else "Unggah mod baru"
    eyebrow = "Perbarui karya" if edit else "Bagikan karya"
    lead = ("Perbarui detail mod atau rilis versi baru untuk pengikutmu."
            if edit else "Isi detail di bawah. Semua mod yang diunggah akan tampil di katalog komunitas.")
    submit_label = "Simpan perubahan" if edit else "Terbitkan mod"

    existing_version = mod["latest_version"] if edit and mod else ""

    body = f"""
    <div class="wrap page form-page">
      {page_head(eyebrow, title, lead)}
      {error_html}
      <form class="mod-form" method="post" action="{action}" enctype="multipart/form-data" novalidate>
        {csrf_field(ctx)}
        <div class="form-main">
          <div class="panel form-panel">
            <h2 class="form-section-title">Informasi mod</h2>
            <div class="field">
              <label for="title">Judul mod <span class="req">*</span></label>
              <input id="title" name="title" type="text" maxlength="80" required
                     value="{h(val('title'))}" placeholder="Contoh: Aetherfall Rebalance">
              <span class="field-hint">3–80 karakter. Jangan pakai nama game sebagai judul.</span>
            </div>
            <div class="field-row">
              <div class="field">
                <label for="game">Game <span class="req">*</span></label>
                <select id="game" name="game" required>{game_options}</select>
              </div>
              <div class="field">
                <label for="cat">Kategori <span class="req">*</span></label>
                <select id="cat" name="cat" required>{cat_options}</select>
              </div>
            </div>
            <div class="field">
              <label for="summary">Ringkasan <span class="req">*</span></label>
              <textarea id="summary" name="summary" rows="2" maxlength="180" required
                        placeholder="Satu kalimat tentang apa yang diubah mod ini.">{h(val('summary'))}</textarea>
              <span class="field-hint">Maks. 180 karakter. Muncul di kartu katalog.</span>
            </div>
            <div class="field">
              <label for="description">Deskripsi lengkap <span class="req">*</span></label>
              <textarea id="description" name="description" rows="10" maxlength="6000" required
                        placeholder="Ceritakan fitur, cara pasang, dan kompatibilitas. Gunakan baris baru dan tanda - untuk daftar.">{h(val('description'))}</textarea>
              <span class="field-hint">Baris yang diawali "- " akan jadi daftar berpoin. Maks. 6000 karakter.</span>
            </div>
            <div class="field-row">
              <div class="field">
                <label for="tags">Tag</label>
                <input id="tags" name="tags" type="text" maxlength="120"
                       value="{h(val('tags'))}" placeholder="hardcore, balancing, combat">
                <span class="field-hint">Pisahkan dengan koma, maks. 5 tag.</span>
              </div>
              <div class="field">
                <label for="license">Lisensi</label>
                <input id="license" name="license" type="text" maxlength="60"
                       value="{h(val('license', 'CC BY-NC-SA 4.0'))}" placeholder="CC BY-NC-SA 4.0">
              </div>
            </div>
          </div>

          <div class="panel form-panel">
            <h2 class="form-section-title">{'Rilis versi baru' if edit else 'File &amp; versi'}</h2>
            <div class="field-row">
              <div class="field">
                <label for="version">{'Versi baru (opsional)' if edit else 'Nomor versi'} <span class="req">{'' if edit else '*'}</span></label>
                <input id="version" name="version" type="text" maxlength="20"{'' if edit else ' required'}
                       value="{h(val('version', existing_version if not edit else ''))}"
                       placeholder="1.0.0">
                <span class="field-hint">{'Isi hanya jika merilis versi baru; kosongkan untuk mengubah detail saja.' if edit else 'Contoh: 1.0.0 atau 0.9.4-beta.'}</span>
              </div>
              <div class="field">
                <label for="file">File mod (ZIP/RAR/7Z)</label>
                <input id="file" name="file" type="file" accept=".zip,.rar,.7z,.pak,.json,.mcpack">
                <span class="field-hint">Maks. 20 MB. Kosongkan untuk memakai file contoh.</span>
              </div>
            </div>
            <div class="field">
              <label for="changelog">Changelog</label>
              <textarea id="changelog" name="changelog" rows="5" maxlength="2000"
                        placeholder="- Perbaikan bug&#10;- Fitur baru">{h(val('changelog', ''))}</textarea>
            </div>
            <div class="drop-zone" data-drop>
              {icon("upload", "ico")}
              <strong>Seret file ke sini</strong>
              <span>atau klik kolom file di atas. File disimpan lokal di server demo.</span>
            </div>
          </div>
        </div>

        <aside class="form-side">
          <div class="side-card">
            <span class="eyebrow">Sebelum terbit</span>
            <ul class="checklist">
              <li>{icon("check", "ico ico-xs")} File tidak berisi malware</li>
              <li>{icon("check", "ico ico-xs")} Kamu punya hak atas asetnya</li>
              <li>{icon("check", "ico ico-xs")} Deskripsi menjelaskan cara pasang</li>
              <li>{icon("check", "ico ico-xs")} Kredit pembuat aset pihak ketiga</li>
            </ul>
            <button class="btn btn-primary btn-block" type="submit">{icon("upload", "ico ico-sm")} {submit_label}</button>
            <a class="btn btn-ghost btn-block" href="{('/mods/' + mod['slug']) if edit else '/mods'}">Batal</a>
          </div>
          {version_rows}
        </aside>
      </form>
    </div>
    """
    return layout(title, body, ctx, active="mods")


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

def dashboard(con, ctx):
    user = ctx["user"]
    stats = user_stats(con, user["id"])
    mods = fetch_mods(con, "WHERE m.author_id = ?", (user["id"],), "m.created_at DESC", 50)
    liked = con.execute(
        """
        SELECT m.slug, m.title, m.cover_a, m.cover_b, g.glyph, r.score
        FROM ratings r JOIN mods m ON m.id = r.mod_id JOIN games g ON g.id = m.game_id
        WHERE r.user_id = ? ORDER BY r.created_at DESC LIMIT 6
        """,
        (user["id"],),
    ).fetchall()
    followed = con.execute(
        """
        SELECT u.* FROM follows f JOIN users u ON u.id = f.following_id
        WHERE f.follower_id = ? ORDER BY f.created_at DESC LIMIT 8
        """,
        (user["id"],),
    ).fetchall()

    if mods:
        rows = ""
        for m in mods:
            rows += f"""
            <tr>
              <td>
                <a class="table-mod" href="/mods/{h(m['slug'])}">
                  <span class="row-thumb tiny" style="--ca:{h(m['cover_a'])};--cb:{h(m['cover_b'])}"><span>{h(m['game_glyph'])}</span></span>
                  <span><strong>{h(m['title'])}</strong><span class="muted small">{h(m['game_name'])} · v{h(m['latest_version'] or '—')}</span></span>
                </a>
              </td>
              <td class="num">{fmt_int(m['downloads'])}</td>
              <td class="num">{("%.1f" % m['rating_avg']).replace(".", ",") if m['rating_avg'] else "—"}</td>
              <td class="num">{m['comment_count']}</td>
              <td class="num muted">{time_ago(m['created_at'])}</td>
              <td><a class="btn btn-ghost btn-xs" href="/mods/{h(m['slug'])}/edit">{icon("edit", "ico ico-xs")} Kelola</a></td>
            </tr>"""
        mods_table = f"""
        <div class="panel table-panel">
          <table class="data-table">
            <thead><tr><th>Mod</th><th class="num">Unduhan</th><th class="num">Rating</th><th class="num">Komentar</th><th class="num">Dibuat</th><th></th></tr></thead>
            <tbody>{rows}</tbody>
          </table>
        </div>"""
    else:
        mods_table = empty_state(
            "Kamu belum punya mod",
            "Folder mod-mu menunggu untuk dibagikan. Mulai dari satu mod kecil pun tidak apa-apa.",
            "Unggah mod pertama", "/mods/new",
        )

    liked_html = ""
    for item in liked:
        liked_html += f"""
        <a class="mini-mod" href="/mods/{h(item['slug'])}">
          <span class="mini-cover" style="--ca:{h(item['cover_a'])};--cb:{h(item['cover_b'])}">{h(item['glyph'])}</span>
          <span class="mini-main"><strong>{h(item['title'])}</strong><span class="muted small">{item['score']}/5 ★</span></span>
        </a>"""
    if not liked_html:
        liked_html = '<p class="muted small">Belum ada rating. Beri penilaian pada mod yang kamu coba.</p>'

    followed_html = "".join(
        f'<a class="mini-mod" href="/u/{h(u["username"])}">{avatar(u["display_name"], u["avatar_color"], "sm")}'
        f'<span class="mini-main"><strong>{h(u["display_name"])}</strong><span class="muted small">@{h(u["username"])}</span></span></a>'
        for u in followed
    ) or '<p class="muted small">Belum mengikuti siapa pun.</p>'

    body = f"""
    <div class="wrap page">
      {page_head(
        "Dashboard modder",
        f"Halo, <span class='accent-text'>{h(user['display_name'].split()[0])}</span>",
        "Ringkasan karya, reputasi, dan aktivitas komunitasmu.",
        f'<a class="btn btn-primary" href="/mods/new">{icon("plus", "ico ico-sm")} Mod baru</a>'
        f'<a class="btn btn-ghost" href="/settings">{icon("settings", "ico ico-sm")} Pengaturan</a>'
      )}
      <div class="stat-cards">
        <div class="stat-card"><span>Mod terbit</span><strong>{stats['mods']}</strong></div>
        <div class="stat-card"><span>Total unduhan</span><strong>{fmt_int(stats['downloads'])}</strong></div>
        <div class="stat-card"><span>Rating rata-rata</span><strong>{(("%.1f" % stats['avg_score']).replace(".", ",")) if stats['avg_score'] else "—"}</strong></div>
        <div class="stat-card"><span>Pengikut</span><strong>{fmt_int(stats['followers'])}</strong></div>
        <div class="stat-card"><span>Suara rating</span><strong>{fmt_int(stats['votes'])}</strong></div>
      </div>
      <div class="section-head compact">
        <h2>Mod kamu</h2>
        <a class="text-link" href="/u/{h(user['username'])}">Lihat profil publik {icon("external", "ico ico-xs")}</a>
      </div>
      {mods_table}
      <div class="split">
        <div class="panel side-list">
          <div class="panel-head"><h3>Rating terakhirku</h3></div>
          {liked_html}
        </div>
        <div class="panel side-list">
          <div class="panel-head"><h3>Modder yang kuikuti</h3></div>
          {followed_html}
        </div>
      </div>
    </div>
    """
    return layout("Dashboard", body, ctx, active="dashboard")


# --------------------------------------------------------------------------
# Profil
# --------------------------------------------------------------------------

def profile(con, ctx, username):
    person = fetch_user(con, username)
    if not person:
        return None
    viewer = ctx.get("user")
    stats = user_stats(con, person["id"])
    mods = fetch_mods(con, "WHERE m.author_id = ?", (person["id"],), "m.downloads DESC", 30)
    is_self = viewer and viewer["id"] == person["id"]
    follows = viewer and viewer["id"] != person["id"] and is_following(con, viewer["id"], person["id"])

    follower_list = con.execute(
        "SELECT COUNT(*) AS n FROM follows WHERE following_id = ?", (person["id"],)
    ).fetchone()["n"]

    if is_self:
        action = f'<a class="btn btn-primary" href="/dashboard">{icon("settings", "ico ico-sm")} Kelola profil</a>'
    elif viewer:
        action = f"""
        <form method="post" action="/u/{h(person['username'])}/follow">
          {csrf_field(ctx)}
          <button class="btn {"btn-outline" if follows else "btn-primary"}" type="submit">
            {icon("check" if follows else "plus", "ico ico-sm")}
            {"Mengikuti" if follows else "Ikuti modder"}
          </button>
        </form>"""
    else:
        action = f'<a class="btn btn-primary" href="/login?next=/u/{h(person['username'])}">{icon("plus", "ico ico-sm")} Ikuti modder</a>'

    cards = "".join(mod_card(m) for m in mods) or empty_state(
        "Belum ada mod", f"{person['display_name']} belum menerbitkan mod."
    )

    body = f"""
    <div class="wrap page profile-page">
      <div class="profile-banner" style="--av:{h(person['avatar_color'])}">
        <div class="profile-banner-grid"></div>
      </div>
      <div class="profile-head">
        {avatar(person['display_name'], person['avatar_color'], 'xl')}
        <div class="profile-main">
          <span class="eyebrow">Modder · bergabung {date_label(person['created_at'])}</span>
          <h1>{h(person['display_name'])}</h1>
          <span class="profile-handle">@{h(person['username'])}</span>
          <p class="profile-bio">{h(person['bio'] or 'Modder ini belum menulis bio.')}</p>
          <div class="profile-actions">{action}</div>
        </div>
        <div class="profile-stats">
          <div><strong>{stats['mods']}</strong><span>mod</span></div>
          <div><strong>{fmt_int(stats['downloads'])}</strong><span>unduhan</span></div>
          <div><strong>{(("%.1f" % stats['avg_score']).replace(".", ",")) if stats['avg_score'] else "—"}</strong><span>rating</span></div>
          <div><strong>{fmt_int(follower_list)}</strong><span>pengikut</span></div>
        </div>
      </div>
      <div class="section-head">
        <h2>Karya {h(person['display_name'].split()[0])}</h2>
        <span class="muted small">{len(mods)} mod diterbitkan</span>
      </div>
      <div class="mod-grid">{cards}</div>
    </div>
    """
    return layout(person["display_name"], body, ctx, active="modders", description=person["bio"])


# --------------------------------------------------------------------------
# Daftar modder & game
# --------------------------------------------------------------------------

def modders(con, ctx):
    people = top_modders(con, 24)
    cards = "".join(
        modder_card(p, {
            "downloads": p["downloads"], "mods": p["mod_count"],
            "followers": p["followers"], "avg_score": p["avg_score"],
        }) for p in people
    )
    stats = site_stats(con)

    body = f"""
    <div class="wrap page">
      {page_head(
        "Papan peringkat",
        "Modder yang bikin game <span class='accent-text'>terasa baru</span>",
        "Diurutkan berdasarkan total unduhan. Rating dan pengikut ikut dihitung sebagai reputasi."
      )}
      <div class="stat-band">
        <div><strong>{fmt_int(stats['modders'])}</strong><span>modder terdaftar</span></div>
        <div><strong>{fmt_int(stats['mods'])}</strong><span>mod diterbitkan</span></div>
        <div><strong>{fmt_int(stats['downloads'])}</strong><span>unduhan komunitas</span></div>
      </div>
      <div class="modder-list">{cards}</div>
    </div>
    """
    return layout("Modder", body, ctx, active="modders")


def games(con, ctx):
    items = all_games(con)
    tiles = "".join(
        f"""
        <a class="game-card" href="/game/{h(g['slug'])}" style="--g:{h(g['accent'])}">
          <div class="game-card-art">
            <span class="game-glyph big">{h(g['glyph'])}</span>
            <span class="game-card-count">{g['mod_count']} mod</span>
          </div>
          <div class="game-card-body">
            <h3>{h(g['name'])}</h3>
            <p>{h(g['tagline'])}</p>
            <span class="game-card-meta">{icon("download", "ico ico-xs")} {fmt_int(g['downloads'])} unduhan {icon("arrow-right", "ico ico-xs")}</span>
          </div>
        </a>"""
        for g in items
    )
    body = f"""
    <div class="wrap page">
      {page_head(
        "Katalog game",
        "Pilih game, lalu <span class='accent-text'>bongkar</span>",
        "Setiap game punya komunitas modder sendiri. Mulai dari sini."
      )}
      <div class="game-card-grid">{tiles}</div>
    </div>
    """
    return layout("Game", body, ctx, active="games")


def game_hub(con, ctx, slug):
    game = con.execute("SELECT * FROM games WHERE slug = ?", (slug,)).fetchone()
    if not game:
        return None
    mods = fetch_mods(con, "WHERE m.game_id = ?", (game["id"],), "m.downloads DESC", 30)
    categories = con.execute(
        """
        SELECT c.*, COUNT(m.id) AS mod_count
        FROM categories c JOIN mods m ON m.category_id = c.id
        WHERE m.game_id = ? GROUP BY c.id ORDER BY mod_count DESC
        """,
        (game["id"],),
    ).fetchall()
    total_downloads = sum(m["downloads"] for m in mods)
    top = mods[0] if mods else None

    chips = "".join(
        f'<a class="filter-chip" href="/mods?game={h(game["slug"])}&cat={h(c["slug"])}">{h(c["name"])} <span>{c["mod_count"]}</span></a>'
        for c in categories
    ) or '<span class="muted small">Belum ada kategori.</span>'

    cards = "".join(mod_card(m) for m in mods) or empty_state(
        "Game ini masih sunyi",
        "Belum ada mod yang diterbitkan. Jadilah pionir untuk game ini.",
        "Unggah mod", f"/mods/new?game={h(game['slug'])}",
    )

    side = ""
    if top:
        side = f"""
        <div class="side-card">
          <span class="eyebrow">Mod terpopuler</span>
          <a class="game-top" href="/mods/{h(top['slug'])}">
            {cover_art(top)}
            <strong>{h(top['title'])}</strong>
            <span>{fmt_int(top['downloads'])} unduhan · {("%.1f" % (top['rating_avg'] or 0)).replace(".", ",")} ★</span>
          </a>
        </div>"""

    body = f"""
    <div class="wrap page game-page">
      <nav class="breadcrumbs"><a href="/">Beranda</a>{icon("arrow-right", "ico ico-xs")}<a href="/games">Game</a>{icon("arrow-right", "ico ico-xs")}<span>{h(game['name'])}</span></nav>
      <div class="game-hero" style="--g:{h(game['accent'])}">
        <div class="game-hero-grid"></div>
        <span class="game-hero-glyph">{h(game['glyph'])}</span>
        <div class="game-hero-copy">
          <span class="eyebrow">Game hub</span>
          <h1>{h(game['name'])}</h1>
          <p>{h(game['tagline'])}</p>
          <div class="game-hero-meta">
            <span><b>{len(mods)}</b> mod</span>
            <span><b>{fmt_int(total_downloads)}</b> unduhan</span>
            <span>{len(categories)} kategori</span>
          </div>
        </div>
      </div>
      <div class="filter-chips">{chips}</div>
      <div class="section-head">
        <h2>Mod untuk {h(game['name'])}</h2>
        <a class="text-link" href="/mods?game={h(game['slug'])}">Lihat di katalog {icon("arrow-right", "ico ico-sm")}</a>
      </div>
      <div class="game-layout">
        <div class="mod-grid">{cards}</div>
        <aside class="game-aside">{side}</aside>
      </div>
    </div>
    """
    return layout(game["name"], body, ctx, active="games", description=game["description"])


# --------------------------------------------------------------------------
# Auth & pengaturan
# --------------------------------------------------------------------------

def auth_page(con, ctx, mode="login", error=None, values=None):
    values = values or {}
    is_login = mode == "login"
    error_html = ""
    if error:
        error_html = f'<div class="form-errors">{icon("bolt", "ico ico-sm")}<ul><li>{h(error)}</li></ul></div>'

    if is_login:
        fields = f"""
        <div class="field">
          <label for="identifier">Email atau username</label>
          <input id="identifier" name="identifier" type="text" required autocomplete="username"
                 value="{h(values.get('identifier', ''))}" placeholder="demo@modjack.id">
        </div>
        <div class="field">
          <label for="password">Kata sandi</label>
          <input id="password" name="password" type="password" required autocomplete="current-password" placeholder="••••••••">
        </div>
        <input type="hidden" name="next" value="{h(values.get('next', ''))}">"""
        submit = "Masuk"
        switch = 'Belum punya akun? <a href="/register">Daftar gratis</a>'
        demo_box = f"""
        <div class="demo-box">
          <span class="eyebrow">Akun demo</span>
          <p>Ingin lihat-lihat dulu? Masuk dengan akun demo:</p>
          <div class="demo-cred">
            <code>demo@modjack.id</code>
            <code>modjack123</code>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" data-fill-demo>Isi otomatis</button>
        </div>"""
    else:
        fields = f"""
        <div class="field">
          <label for="display_name">Nama tampilan</label>
          <input id="display_name" name="display_name" type="text" maxlength="40" required
                 value="{h(values.get('display_name', ''))}" placeholder="Nama yang dilihat orang lain">
        </div>
        <div class="field">
          <label for="username">Username</label>
          <input id="username" name="username" type="text" maxlength="20" required
                 value="{h(values.get('username', ''))}" placeholder="huruf, angka, garis bawah">
          <span class="field-hint">3–20 karakter. Huruf, angka, dan garis bawah.</span>
        </div>
        <div class="field">
          <label for="email">Email</label>
          <input id="email" name="email" type="email" required autocomplete="email"
                 value="{h(values.get('email', ''))}" placeholder="kamu@email.com">
        </div>
        <div class="field">
          <label for="password">Kata sandi</label>
          <input id="password" name="password" type="password" required minlength="8" autocomplete="new-password" placeholder="Minimal 8 karakter">
        </div>
        <div class="field">
          <label for="password2">Ulangi kata sandi</label>
          <input id="password2" name="password2" type="password" required minlength="8" autocomplete="new-password" placeholder="Ulangi kata sandi">
        </div>"""
        submit = "Buat akun"
        switch = 'Sudah punya akun? <a href="/login">Masuk</a>'
        demo_box = ""

    body = f"""
    <div class="auth-page">
      <div class="auth-art">
        <div class="auth-art-grid"></div>
        <div class="auth-quote">
          <span class="eyebrow">Modjack</span>
          <h2>"Game terbaik adalah game yang kamu tulis ulang sendiri."</h2>
          <p>Bergabung dengan {fmt_int(site_stats(con)['modders'])} modder yang sudah membagikan karya mereka.</p>
        </div>
        <div class="auth-art-tags">
          <span>#rebalance</span><span>#4ktexture</span><span>#totalconversion</span><span>#synthwave</span>
        </div>
      </div>
      <div class="auth-card">
        <a class="brand auth-brand" href="/">MOD<span class="brand-slash">/</span>JACK</a>
        <h1>{'Masuk ke komunitas' if is_login else 'Buat akun modder'}</h1>
        <p class="auth-lead">{'Lanjutkan dari tempat kamu berhenti.' if is_login else 'Gratis, dan langsung bisa mengunggah mod.'}</p>
        {error_html}
        <form class="auth-form" method="post" action="{'/login' if is_login else '/register'}">
          {csrf_field(ctx)}
          {fields}
          <button class="btn btn-primary btn-block btn-lg" type="submit">{submit}</button>
        </form>
        <p class="auth-switch">{switch}</p>
        {demo_box}
      </div>
    </div>
    """
    return layout("Masuk" if is_login else "Daftar", body, ctx, active="auth", body_class="auth-body")


def settings_page(con, ctx, error=None, values=None):
    user = ctx["user"]
    values = values or {}
    error_html = ""
    if error:
        error_html = f'<div class="form-errors">{icon("bolt", "ico ico-sm")}<ul><li>{h(error)}</li></ul></div>'

    colors = ["#ff6a1f", "#8b6cff", "#ff2e88", "#37e6c8", "#b8e04a", "#ffb020", "#6ca8ff", "#ff5c8a"]
    swatches = ""
    current_color = values.get("avatar_color", user["avatar_color"])
    for c in colors:
        checked = " checked" if c.lower() == current_color.lower() else ""
        swatches += (
            f'<label class="swatch" style="--av:{h(c)}">'
            f'<input type="radio" name="avatar_color" value="{h(c)}"{checked}>'
            f'<span></span></label>'
        )

    body = f"""
    <div class="wrap page form-page">
      {page_head("Akun", "Pengaturan profil", "Perbarui identitas dan keamanan akunmu.")}
      {error_html}
      <div class="settings-grid">
        <form class="panel form-panel" method="post" action="/settings">
          {csrf_field(ctx)}
          <h2 class="form-section-title">Profil publik</h2>
          <div class="field">
            <label for="display_name">Nama tampilan</label>
            <input id="display_name" name="display_name" maxlength="40" required
                   value="{h(values.get('display_name', user['display_name']))}">
          </div>
          <div class="field">
            <label for="bio">Bio</label>
            <textarea id="bio" name="bio" rows="4" maxlength="500"
                      placeholder="Ceritakan gaya modding-mu...">{h(values.get('bio', user['bio']))}</textarea>
            <span class="field-hint">Maks. 500 karakter. Muncul di profil dan halaman mod.</span>
          </div>
          <div class="field">
            <label>Warna avatar</label>
            <div class="swatches">{swatches}</div>
          </div>
          <button class="btn btn-primary" type="submit">Simpan profil</button>
        </form>

        <div class="settings-side">
          <div class="panel side-card account-card">
            <span class="eyebrow">Akun</span>
            <div class="account-row">{avatar(user['display_name'], user['avatar_color'], 'md')}<div><strong>@{h(user['username'])}</strong><span class="muted small">{h(user['email'])}</span></div></div>
            <p class="muted small">Bergabung {date_label(user['created_at'])}</p>
            <a class="btn btn-ghost btn-sm btn-block" href="/u/{h(user['username'])}">Lihat profil publik {icon("external", "ico ico-xs")}</a>
          </div>
          <form class="panel form-panel" method="post" action="/settings/password">
            {csrf_field(ctx)}
            <h2 class="form-section-title">Ganti kata sandi</h2>
            <div class="field"><label for="current">Kata sandi saat ini</label><input id="current" name="current" type="password" required autocomplete="current-password"></div>
            <div class="field"><label for="new">Kata sandi baru</label><input id="new" name="new" type="password" required minlength="8" autocomplete="new-password"><span class="field-hint">Minimal 8 karakter.</span></div>
            <div class="field"><label for="new2">Ulangi kata sandi baru</label><input id="new2" name="new2" type="password" required minlength="8" autocomplete="new-password"></div>
            <button class="btn btn-outline btn-sm" type="submit">Perbarui kata sandi</button>
          </form>
          <form method="post" action="/logout">
            {csrf_field(ctx)}
            <button class="btn btn-ghost btn-block" type="submit">{icon("logout", "ico ico-sm")} Keluar dari akun</button>
          </form>
        </div>
      </div>
    </div>
    """
    return layout("Pengaturan", body, ctx, active="settings")


def about(con, ctx):
    stats = site_stats(con)
    body = f"""
    <div class="wrap page about-page">
      {page_head(
        "Tentang",
        "Modjack itu <span class='accent-text'>bengkel</span>, bukan toko",
        "Tempat modder membagikan karya tanpa algoritma yang menyembunyikannya."
      )}
      <div class="about-grid">
        <div class="prose panel about-panel">
          <h2>Kenapa Modjack ada</h2>
          <p>Kebanyakan platform modding dirancang untuk mengumpulkan unduhan sebanyak mungkin. Kami merancang Modjack untuk hal yang lebih sederhana: membuat karya bagus mudah ditemukan, dan membuat modder mudah dipercaya.</p>
          <p>Setiap mod punya changelog yang jelas, setiap penilaian datang dari akun nyata, dan setiap modder punya halaman profil yang menampilkan rekam jejaknya — bukan hanya angka unduhan.</p>
          <h2>Cara kerjanya</h2>
          <ul>
            <li><strong>Unggah</strong> — buat halaman mod, tulis changelog, lampirkan file.</li>
            <li><strong>Ditemukan</strong> — katalog bisa difilter per game, kategori, rating, dan popularitas.</li>
            <li><strong>Dinilai</strong> — satu rating per akun per mod. Komentar tetap terbuka untuk diskusi.</li>
            <li><strong>Dipercaya</strong> — reputasi modder dibangun dari karya, rating, dan pengikut.</li>
          </ul>
          <h2>Teknis</h2>
          <p>Modjack berjalan di atas Python standard library: <code>http.server</code> untuk server, <code>sqlite3</code> untuk database, dan HTML yang dirender di server. Tidak ada framework JavaScript, tidak ada pelacakan, tidak ada iklan. Total dependensi eksternal: nol.</p>
        </div>
        <aside class="about-side">
          <div class="panel stat-card tall"><span>Mod diterbitkan</span><strong>{fmt_int(stats['mods'])}</strong></div>
          <div class="panel stat-card tall"><span>Unduhan dibagikan</span><strong>{fmt_int(stats['downloads'])}</strong></div>
          <div class="panel stat-card tall"><span>Ulasan komunitas</span><strong>{fmt_int(stats['comments'] + stats['ratings'])}</strong></div>
          <div class="panel about-cta">
            <span class="eyebrow">Mulai sekarang</span>
            <h3>Bikin akun, unggah satu mod.</h3>
            <a class="btn btn-primary btn-block" href="/register">Daftar gratis</a>
          </div>
        </aside>
      </div>
    </div>
    """
    return layout("Tentang", body, ctx, active="about")


def not_found(con, ctx):
    body = f"""
    <div class="wrap page">
      <div class="error-page">
        <span class="error-code">404</span>
        <h1>Mod ini hilang dari folder.</h1>
        <p>Halaman yang kamu cari tidak ada, sudah dipindah, atau mungkin belum pernah dibuat.</p>
        <div class="hero-actions">
          <a class="btn btn-primary" href="/mods">{icon("search", "ico ico-sm")} Cari mod</a>
          <a class="btn btn-outline" href="/">Kembali ke beranda</a>
        </div>
      </div>
    </div>
    """
    return layout("Tidak ditemukan", body, ctx), 404
