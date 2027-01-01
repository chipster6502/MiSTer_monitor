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

"""
Titles that are not a ROM: programs that draw on the MiSTer without loading a
game file, so there is nothing to hash and no ScreenScraper system to ask. The
server supplies the title and, when there is one, the picture.

supplied_title() returns None, or a dict with:
  core   display name of the provider
  game   title to show, safe to use as a file name ('' when only the provider
         is known)
  cover  absolute path of a JPEG owned by the provider, '' when there is none

Everything here reads /tmp and /proc only, and never raises.
"""
import json
import os
import re

HIFI_CORE = 'MiSTer Hi-Fi'
HIFI_NOW = '/tmp/misterhifi-now.json'
HIFI_COVER = '/tmp/misterhifi-cover.jpg'
PROC_DIR = '/proc'

PINEDRA_CORE = 'Pinedra'
# Its shortcuts name the core 'p_<Title>'. Asking for a capital somewhere keeps
# an arcade set name, always lower case, from matching.
_PINEDRA_RE = re.compile(r'^p_(.*[A-Z].*)$')

_TITLE_MAX = 80


def _clean(text):
    """One line without the characters FAT rejects: the display caches the
    picture under this name."""
    text = str(text or '')
    # Hi-Fi passes UTF-16 tags on as raw bytes: a broken byte-order mark, then a
    # NUL beside every Latin letter. Dropping both gives the text back, except
    # for accented letters, already lost in the file it writes.
    if '\x00' in text:
        text = text.replace('\x00', '').replace('\ufffd', '')
    text = re.sub(r'[\x00-\x1f\x7f]', ' ', text)
    text = re.sub(r'[/\\:*?<>|"]', '-', text)
    return ' '.join(text.split())[:_TITLE_MAX].rstrip(' .')


def _hifi_running():
    """Hi-Fi leaves its hand-off file behind when it is killed, so the file
    alone does not prove that it is playing."""
    try:
        pids = [p for p in os.listdir(PROC_DIR) if p.isdigit()]
    except OSError:
        return False
    for pid in pids:
        try:
            with open(os.path.join(PROC_DIR, pid, 'comm'), 'r') as f:
                comm = f.read().strip()
        except OSError:
            continue
        if comm.startswith('mister_hifi') or comm == 'HiFi':
            return True
    return False


def _hifi(corename):
    name = corename.upper()
    # It draws over the menu core, or runs as a hybrid core of its own.
    if not (name in ('', 'MENU', 'HIFI') or name.startswith('HIFI_')):
        return None
    try:
        with open(HIFI_NOW, 'r', encoding='utf-8') as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict) or not _hifi_running():
        return None
    artist = _clean(info.get('artist'))
    # The album, not the track: the cover belongs to it, and the title would
    # otherwise reload the picture on every song.
    album = _clean(info.get('album')) or _clean(info.get('title'))
    game = _clean(' - '.join(t for t in (artist, album) if t))
    cover = HIFI_COVER if info.get('cover') and os.path.isfile(HIFI_COVER) else ''
    return {'core': HIFI_CORE, 'game': game, 'cover': cover}


def supplied_title(corename):
    corename = (corename or '').strip()
    m = _PINEDRA_RE.match(corename)
    if m:
        return {'core': PINEDRA_CORE, 'game': _clean(m.group(1)), 'cover': ''}
    return _hifi(corename)
