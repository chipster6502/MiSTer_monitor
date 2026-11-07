#!/usr/bin/env python3
# MiSTer Monitor — MiSTer-side server
# Copyright (C) 2025-2026 chipster6502
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public
# License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.

# =============================================================================
# manuals.py — game manual pages for MiSTer Monitor
# =============================================================================
# Finds the PDF manual of the loaded game under docs/<System>/<subfolder>/, the
# layout used by the community Game Manuals databases, and renders single pages
# to JPEG at the size the display asks for. The display cannot read PDF, so it
# only ever receives ready-to-draw JPEGs.
#
# Rendering uses two static binaries shipped next to this file in bin/:
#   mutool  (MuPDF)          page -> PPM raster
#   cjpeg   (libjpeg-turbo)  PPM  -> JPEG (mutool has no JPEG output)
#
# The state snapshot comes from the server; this module never reads the
# server's globals, so it imports nothing from it.
# =============================================================================

import difflib
import hashlib
import os
import re
import struct
import subprocess
import threading
import time
import unicodedata

_HERE  = os.path.dirname(os.path.abspath(__file__))
MUTOOL = os.path.join(_HERE, 'bin', 'mutool')
CJPEG  = os.path.join(_HERE, 'bin', 'cjpeg')

_MOUNTS = ['/media/fat'] + ['/media/usb%d' % i for i in range(8)]

# Friendly system name (as the server resolves it) -> folders under docs/.
# Several systems share a folder because their databases install there.
_SYSTEM_DOCS = {
    'Nintendo NES/Famicom':            ['NES'],
    'Famicom Disk System':             ['NES'],
    'Super Nintendo/Super Famicom':    ['SNES'],
    'Nintendo 64':                     ['N64'],
    'Nintendo Game Boy':               ['GAMEBOY'],
    'Nintendo Game Boy Color':         ['GAMEBOY'],
    'Nintendo Super Game Boy':         ['GAMEBOY'],
    'Nintendo Game Boy Advance':       ['GBA'],
    'Nintendo Game Boy Advance 2P':    ['GBA'],
    'Nintendo Game & Watch':           ['Game And Watch'],
    'Nintendo Virtual Boy':            ['VirtualBoy'],
    'Pokemon Mini':                    ['PokemonMini'],
    'Sega Genesis/Mega Drive':         ['MegaDrive'],
    'Sega Master System':              ['SMS'],
    'Sega SG-1000':                    ['SMS'],
    'Sega Game Gear':                  ['GameGear'],
    'Sega Mega-CD':                    ['MegaCD'],
    'Sega Genesis/Megadrive 32X':      ['S32X'],
    'Sega Saturn':                     ['Saturn'],
    'TurboGrafx-16/PC Engine':         ['TGFX16'],
    'TurboGrafx-16/PC Engine CD-Rom':  ['TGFX16'],
    'Sony PlayStation':                ['PSX'],
    'Atari 2600':                      ['ATARI2600'],
    'Atari 5200':                      ['ATARI5200'],
    'Atari 7800':                      ['ATARI7800'],
    'Atari 8bit':                      ['ATARI800'],
    'Atari Lynx':                      ['AtariLynx'],
    'Atari Lynx (2P)':                 ['AtariLynx'],
    'Atari Jaguar':                    ['Jaguar'],
    'Neo-Geo':                         ['NEOGEO'],
    'Neo-Geo CD':                      ['NEOGEO'],
    'Neo-Geo Pocket':                  ['NeoGeoPocket'],
    'Neo Geo Pocket':                  ['NeoGeoPocket'],
    'Neo-Geo Pocket Color':            ['NGPC'],
    'Neo Geo Pocket Color':            ['NGPC'],
    'Bandai WonderSwan':               ['WonderSwanColor'],
    'Bandai WonderSwan Color':         ['WonderSwanColor'],
    'Colecovision':                    ['Coleco'],
    'Mattel/INTV Intellivision':       ['Intellivision'],
    'Vectrex':                         ['VECTREX'],
    'Videopac G7000/Odyssey 2':        ['ODYSSEY2'],
    'Channel F':                       ['ChannelF'],
    'Bally Astrocade':                 ['Astrocade'],
    'Arcadia 2001':                    ['Arcadia'],
    'Interton VC 4000':                ['VC4000'],
    'VTech CreatiVision':              ['CreatiVision'],
    'Watara Supervision':              ['SuperVision'],
    'Tiger Game.com':                  ['gamecom'],
    'Tomy Tutor / Pyuta / Pyuta Jr.':  ['TomyTutor'],
    'Adventure Vision':                ['AVision'],
    'BBC Bridge Companion':            ['BBCBridgeCompanion'],
    'Tamagotchi':                      ['Tamagotchi'],
    '3DO Interactive Multiplayer':     ['3DO'],
    'Philips CD-i':                    ['CD-i'],
}

_FUZZY_CUTOFF = 0.86
_DEFAULT_H    = 620                     # image area of the 1280x720 displays
_RENDER_DIR   = '/tmp/mister_monitor_manuals'
_RENDER_CAP   = 32 * 1024 * 1024        # tmpfs budget for rendered pages
_DRAW_TIMEOUT = 30
_JPEG_TIMEOUT = 15

_lock = threading.Lock()                # guards the caches below
_index_cache = {}                       # system dir -> (signature, {stem_lower: path}, {norm: path})
_pages_cache = {}                       # (path, mtime_ns, size) -> page count
_resolved = {'key': None, 'result': None}
_render_locks = {}                      # jpg path -> Lock (one render per page)
_render_slot = threading.Semaphore(1)   # one mutool at a time: it is RAM-heavy


# --- Title normalisation ------------------------------------------------------

_TAGS = re.compile(r'\s*[\(\[][^\)\]]*[\)\]]')
_TRAILING_ARTICLE = re.compile(r'^(.*),\s*(the|a|an)$', re.IGNORECASE)
_LEADING_ARTICLE = re.compile(r'^(the|a|an)\s+')


def _strip_tags(name):
    """Drops (region), [hack] and similar groups from a file name."""
    return _TAGS.sub('', name).strip()


def _norm(title):
    """Comparison key: case, accents, punctuation and articles removed."""
    t = unicodedata.normalize('NFKD', title)
    t = ''.join(c for c in t if not unicodedata.combining(c))
    t = t.strip()
    m = _TRAILING_ARTICLE.match(t)
    if m:
        t = m.group(2) + ' ' + m.group(1)
    t = t.lower().replace('&', ' and ').replace("'", '')
    t = re.sub(r'[^a-z0-9]+', ' ', t).strip()
    return _LEADING_ARTICLE.sub('', t)


_NUMBER = re.compile(r'^(\d+|i{1,3}|iv|v|vi{1,3}|ix|x)$')


def _numbers(key):
    """Sequel markers of a comparison key. A close match with different ones is
    another game of the series, not a misspelling."""
    return [w for w in key.split() if _NUMBER.match(w)]


# --- Manual index ------------------------------------------------------------

def _system_dirs(folders):
    """Existing docs/<folder> directories on every mount. Folder names are
    matched case-insensitively."""
    wanted = {f.lower() for f in folders}
    dirs = []
    for mount in _MOUNTS:
        docs = os.path.join(mount, 'docs')
        try:
            entries = os.listdir(docs)
        except OSError:
            continue
        for e in entries:
            p = os.path.join(docs, e)
            if e.lower() in wanted and os.path.isdir(p):
                dirs.append(p)
    return dirs


def _signature(system_dir):
    """mtimes of the system folder and its subfolders: adding or removing a
    manual changes one of them."""
    sig = []
    try:
        sig.append(os.stat(system_dir).st_mtime_ns)
        for e in sorted(os.listdir(system_dir)):
            p = os.path.join(system_dir, e)
            if os.path.isdir(p):
                sig.append((e, os.stat(p).st_mtime_ns))
    except OSError:
        pass
    return tuple(sig)


def _index(system_dir):
    """PDFs directly in the system folder and one level below it."""
    sig = _signature(system_dir)
    with _lock:
        cached = _index_cache.get(system_dir)
        if cached and cached[0] == sig:
            return cached[1], cached[2]
    by_stem, by_norm = {}, {}
    candidates = [system_dir]
    try:
        candidates += [os.path.join(system_dir, e) for e in sorted(os.listdir(system_dir))]
    except OSError:
        pass
    for d in candidates:
        if not os.path.isdir(d):
            continue
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if not n.lower().endswith('.pdf'):
                continue
            stem = n[:-4]
            path = os.path.join(d, n)
            by_stem.setdefault(stem.lower(), path)
            by_norm.setdefault(_norm(stem), path)
    with _lock:
        _index_cache[system_dir] = (sig, by_stem, by_norm)
    return by_stem, by_norm


def _find_manual(system, game):
    """(path, match, reason). match is 'exact', 'normalized' or 'fuzzy'."""
    folders = _SYSTEM_DOCS.get(system)
    if not folders:
        return None, '', 'unsupported_system'
    dirs = _system_dirs(folders)
    if not dirs:
        return None, '', 'no_docs_folder'
    title = _strip_tags(game)
    key = _norm(title)
    indexes = [_index(d) for d in dirs]
    for by_stem, _ in indexes:
        if title.lower() in by_stem:
            return by_stem[title.lower()], 'exact', ''
    for _, by_norm in indexes:
        if key in by_norm:
            return by_norm[key], 'normalized', ''
    numbers = _numbers(key)
    for _, by_norm in indexes:
        for close in difflib.get_close_matches(key, list(by_norm), n=5,
                                               cutoff=_FUZZY_CUTOFF):
            if _numbers(close) == numbers:
                return by_norm[close], 'fuzzy', ''
    return None, '', 'no_manual_for_game'


def _resolve(snap):
    """Manual for the snapshot's game, cached per identity and index state."""
    if not snap.get('game') or snap.get('is_arcade'):
        return None, '', 'no_game_loaded' if not snap.get('game') else 'unsupported_system'
    system = snap.get('game_system') or snap.get('core') or ''
    dirs = _system_dirs(_SYSTEM_DOCS.get(system, []))
    key = (snap.get('seq'), system, snap.get('game'), tuple(_signature(d) for d in dirs))
    with _lock:
        if _resolved['key'] == key:
            return _resolved['result']
    result = _find_manual(system, snap['game'])
    if result[0]:
        print("\U0001f4d6 manual (%s): %s" % (result[1], result[0]))
    with _lock:
        _resolved['key'] = key
        _resolved['result'] = result
    return result


# --- PDF facts ---------------------------------------------------------------

def _renderer_ok():
    return os.access(MUTOOL, os.X_OK) and os.access(CJPEG, os.X_OK)


def _page_count(path):
    st = os.stat(path)
    k = (path, st.st_mtime_ns, st.st_size)
    with _lock:
        if k in _pages_cache:
            return _pages_cache[k]
    out = subprocess.run([MUTOOL, 'info', path], capture_output=True,
                         timeout=_DRAW_TIMEOUT).stdout.decode('utf-8', 'replace')
    m = re.search(r'Pages:\s*(\d+)', out)
    pages = int(m.group(1)) if m else 0
    with _lock:
        _pages_cache[k] = pages
    return pages


# Last page read in the MiSTer's own PDF viewer, from docs/pdfviewer.meta.
# Read-only mirror of that viewer's lookup: an open-addressing table keyed by an
# FNV-1a hash of sampled file content plus the system folder and file name.
_META_MAGIC   = 0x4D455441
_META_VERSION = 2
_META_HEADER  = 8
_META_SLOT    = 258
_META_SLOTS   = (16 * 1024 * 1024 - _META_HEADER) // _META_SLOT
_META_BITS    = (_META_SLOTS - 1).bit_length()
_META_PROBE   = 50
_FNV_OFFSET   = 14695981039346656037
_FNV_PRIME    = 1099511628211
_M64          = (1 << 64) - 1


def _fnv1a(data, h):
    for b in data:
        h = ((h ^ b) * _FNV_PRIME) & _M64
    return h


def _meta_key(path, system, basename):
    size = os.path.getsize(path)
    if size == 0:
        return 0
    h = _FNV_OFFSET
    with open(path, 'rb') as f:
        if size <= 4096 * 5:
            h = _fnv1a(f.read(), h)
        else:
            for off in (size // 20, size // 4, size * 9 // 20,
                        size * 13 // 20, size * 17 // 20):
                f.seek(off)
                h = _fnv1a(f.read(4096), h)
    h = _fnv1a((system + basename).encode('utf-8'), h)
    return h or 2


def _resume_page(path):
    """1-based page the TV viewer was left on, or 0 when unknown."""
    try:
        pos = path.find('docs/')
        if pos < 0:
            return 0
        root = path[:pos + 5]
        rel = path[pos + 5:]
        parts = rel.split('/')
        if len(parts) < 2 or len(rel.encode('utf-8')) >= 256:
            return 0
        meta = root + 'pdfviewer.meta'
        if not os.path.isfile(meta):
            return 0
        key = _meta_key(path, parts[0], parts[-1])
        if not key:
            return 0
        rel_b = rel.encode('utf-8')
        with open(meta, 'rb') as f:
            magic, version, _ = struct.unpack('<IHH', f.read(_META_HEADER))
            if magic != _META_MAGIC or version != _META_VERSION:
                return 0
            i = ((key * 11400714819323198485) & _M64) >> (64 - _META_BITS)
            i %= _META_SLOTS
            for _ in range(_META_PROBE):
                f.seek(_META_HEADER + i * _META_SLOT)
                slot = f.read(_META_SLOT)
                if len(slot) != _META_SLOT or slot[0] == 0:
                    return 0
                if slot[:256].split(b'\0', 1)[0] == rel_b:
                    page = struct.unpack('<H', slot[256:258])[0]
                    return page + 1 if page > 0 else 0
                i = (i + 1) % _META_SLOTS
    except (OSError, struct.error):
        pass
    return 0


# --- Rendering ---------------------------------------------------------------

def _clamp(value, lo, hi, default):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def _trim_render_dir():
    """Keeps rendered pages under the tmpfs budget, oldest out first."""
    try:
        files = []
        for root, _, names in os.walk(_RENDER_DIR):
            for n in names:
                p = os.path.join(root, n)
                st = os.stat(p)
                files.append((st.st_mtime, st.st_size, p))
        total = sum(f[1] for f in files)
        for _, size, p in sorted(files):
            if total <= _RENDER_CAP:
                break
            os.remove(p)
            total -= size
    except OSError:
        pass


def _render(pdf, page, w, h, q):
    """Path of the JPEG for one page, rendering it if needed. None on failure."""
    st = os.stat(pdf)
    doc_id = hashlib.md5(('%s|%d|%d' % (pdf, st.st_mtime_ns, st.st_size))
                         .encode('utf-8')).hexdigest()[:16]
    out_dir = os.path.join(_RENDER_DIR, doc_id)
    jpg = os.path.join(out_dir, 'p%d_w%d_h%d_q%d.jpg' % (page, w, h, q))
    with _lock:
        lk = _render_locks.setdefault(jpg, threading.Lock())
    with lk:
        if os.path.isfile(jpg):
            os.utime(jpg)
            return jpg
        os.makedirs(out_dir, exist_ok=True)
        ppm = jpg[:-4] + '.ppm'
        tmp = jpg + '.tmp'
        cmd = [MUTOOL, 'draw', '-q', '-o', ppm]
        if w:
            cmd += ['-w', str(w)]
        if h:
            cmd += ['-h', str(h)]
        cmd += [pdf, str(page)]
        try:
            with _render_slot:
                subprocess.run(cmd, check=True, timeout=_DRAW_TIMEOUT,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run([CJPEG, '-quality', str(q), '-outfile', tmp, ppm],
                           check=True, timeout=_JPEG_TIMEOUT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            os.replace(tmp, jpg)
        except (OSError, subprocess.SubprocessError) as e:
            print("⚠️ manual page %d render failed: %s" % (page, e))
            return None
        finally:
            for p in (ppm, tmp):
                try:
                    os.remove(p)
                except OSError:
                    pass
    _trim_render_dir()
    return jpg


def _prefetch(pdf, page, w, h, q):
    threading.Thread(target=_render, args=(pdf, page, w, h, q), daemon=True).start()


# --- Public API --------------------------------------------------------------

def get_manual_info(snap):
    """JSON body for /manuals/info."""
    path, match, reason = _resolve(snap)
    base = {'seq': snap.get('seq', 0), 'timestamp': int(time.time())}
    if not path:
        base.update(available=False, reason=reason)
        return base
    title = os.path.basename(path)[:-4]
    system = path[path.find('docs/') + 5:].split('/')[0]
    if not _renderer_ok():
        base.update(available=False, reason='no_renderer', title=title, system=system)
        return base
    try:
        pages = _page_count(path)
    except (OSError, subprocess.SubprocessError):
        pages = 0
    if pages <= 0:
        base.update(available=False, reason='unreadable_manual', title=title, system=system)
        return base
    base.update(available=True, pages=pages, title=title, system=system, match=match)
    resume = _resume_page(path)
    if 0 < resume <= pages:
        base['resume_page'] = resume
    return base


def get_manual_page(snap, query):
    """(status, body, content_type, headers) for /manuals/page.

    query: dict of single values, n (1-based page), w, h, q. With w and h both
    0 the page is fitted to the default image height.
    """
    path, _, reason = _resolve(snap)
    if not path:
        return 404, reason, 'text/plain', {}
    if not _renderer_ok():
        return 503, 'no_renderer', 'text/plain', {}
    try:
        pages = _page_count(path)
    except (OSError, subprocess.SubprocessError):
        pages = 0
    n = _clamp(query.get('n'), 0, 100000, 0)
    if pages <= 0 or n < 1 or n > pages:
        return 404, 'page out of range', 'text/plain', {}
    w = _clamp(query.get('w'), 0, 1300, 0)
    h = _clamp(query.get('h'), 0, 1300, 0)
    w = w if w >= 64 else 0
    h = h if h >= 64 else 0
    if not w and not h:
        h = _DEFAULT_H
    q = _clamp(query.get('q'), 40, 92, 80)
    jpg = _render(path, n, w, h, q)
    if not jpg:
        return 500, 'render failed', 'text/plain', {}
    try:
        with open(jpg, 'rb') as f:
            body = f.read()
    except OSError:
        return 500, 'render unreadable', 'text/plain', {}
    if n < pages:
        _prefetch(path, n + 1, w, h, q)
    headers = {'X-Page': str(n), 'X-Page-Count': str(pages),
               'X-Manual-Seq': str(snap.get('seq', 0))}
    return 200, body, 'image/jpeg', headers
