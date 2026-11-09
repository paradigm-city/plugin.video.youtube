# -*- coding: utf-8 -*-
"""

    Copyright (C) 2026 paradigm_city

    SPDX-License-Identifier: GPL-2.0-only
    See LICENSES/GPL-2.0-only for more information.

    One-time import of an existing plugin.video.youtube installation into
    this add-on (plugin.video.youtube-paradigm), which has its own add-on id
    and therefore its own, initially empty, data folder.

    Runs from the service before anything else touches the data folder:
    - settings changed from their defaults are applied through Kodi's
      settings API (Kodi may already hold this add-on's settings in memory,
      so overwriting settings.xml on disk would be lost)
    - everything else in the old data folder is copied: sign-in and API keys
      (access_manager.json, api_keys.json) and the per-user folders with
      history, bookmarks, watch later, search history, feeds and caches.
      SQLite databases are copied with the backup API, so a consistent copy
      is made even while the original add-on's service has them open.
    - the original add-on is left untouched; the user can choose to
      disable it. Both can run side by side: this add-on uses its own
      HTTP server port (see SKIPPED_SETTINGS).

    A marker file in this add-on's data folder records the outcome so the
    migration is offered only once.
"""

from __future__ import absolute_import, division, unicode_literals

import json
import os
import shutil
import sqlite3
import time

from .compatibility import xbmc, xbmcaddon, xbmcgui, xbmcvfs
from .constants import ADDON_ID, DATA_PATH


FROM_ADDON_ID = 'plugin.video.youtube'
FROM_DATA_PATH = 'special://profile/addon_data/' + FROM_ADDON_ID
MARKER_FILE = 'migration.json'

# Settings that must keep this add-on's own value
SKIPPED_SETTINGS = frozenset((
    # both services may run at the same time and need different ports
    'kodion.http.port',
))
# Applied by Kodi's settings API instead of being copied
SETTINGS_FILE = 'settings.xml'
# Copied last: its presence means the data folder is in use
IN_USE_FILE = 'access_manager.json'
# SQLite side files, the backup API copies their content into the database
SQLITE_SUFFIXES = ('.sqlite', '.db')
SKIPPED_SUFFIXES = ('-wal', '-shm', '-journal')

STRING_IMPORT_QUESTION = 30843
STRING_IMPORT_DONE = 30844
STRING_DISABLE_QUESTION = 30845
STRING_IMPORT_FAILED = 30846


def _log(msg, level=xbmc.LOGINFO):
    xbmc.log('[{0}] migration: {1}'.format(ADDON_ID, msg), level)


def _jsonrpc(method, **params):
    response = xbmc.executeJSONRPC(json.dumps({
        'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params,
    }))
    return json.loads(response)


def _old_addon_enabled():
    response = _jsonrpc('Addons.GetAddonDetails',
                        addonid=FROM_ADDON_ID,
                        properties=['enabled'])
    details = response.get('result', {}).get('addon')
    return bool(details and details.get('enabled'))


def _write_marker(path, status, **details):
    details.update({
        'from': FROM_ADDON_ID,
        'status': status,
        'time': time.strftime('%Y-%m-%d %H:%M:%S'),
    })
    if not os.path.isdir(path):
        os.makedirs(path)
    with open(os.path.join(path, MARKER_FILE), 'w') as marker:
        json.dump(details, marker, indent=2)


def _read_settings(path):
    """Non-default values of a Kodi settings.xml (version 1 and 2 formats)."""
    import xml.etree.ElementTree as ET

    values = []
    if not os.path.isfile(path):
        return values
    for setting in ET.parse(path).getroot().iter('setting'):
        setting_id = setting.get('id')
        if not setting_id or setting_id in SKIPPED_SETTINGS:
            continue
        if setting.get('default') == 'true':
            continue
        value = setting.get('value')
        if value is None:
            value = setting.text or ''
        values.append((setting_id, value))
    return values


def _apply_settings(values):
    addon = xbmcaddon.Addon(ADDON_ID)
    failed = []
    for setting_id, value in values:
        try:
            addon.setSetting(setting_id, value)
        except Exception as exc:  # pylint: disable=broad-except
            failed.append(setting_id)
            _log('setting {0!r} not applied: {1!r}'.format(setting_id, exc),
                 xbmc.LOGWARNING)
    return len(values) - len(failed)


def _copy_sqlite(src, dst):
    source = sqlite3.connect(src, timeout=10)
    try:
        target = sqlite3.connect(dst)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def _copy_files(src_root, dst_root):
    """Copy the data folder, except settings.xml, IN_USE_FILE goes last."""
    copied = 0
    deferred = None
    for dirpath, _, filenames in os.walk(src_root):
        rel_dir = os.path.relpath(dirpath, src_root)
        dst_dir = os.path.normpath(os.path.join(dst_root, rel_dir))
        if not os.path.isdir(dst_dir):
            os.makedirs(dst_dir)
        for name in filenames:
            if name.endswith(SKIPPED_SUFFIXES):
                continue
            src = os.path.join(dirpath, name)
            dst = os.path.join(dst_dir, name)
            if rel_dir == os.curdir:
                if name in (SETTINGS_FILE, MARKER_FILE):
                    continue
                if name == IN_USE_FILE:
                    deferred = (src, dst)
                    continue
            if name.endswith(SQLITE_SUFFIXES):
                try:
                    _copy_sqlite(src, dst)
                except sqlite3.Error as exc:
                    _log('backup of {0} failed ({1!r}), copying file'
                         .format(src, exc), xbmc.LOGWARNING)
                    shutil.copy2(src, dst)
            else:
                shutil.copy2(src, dst)
            copied += 1
    if deferred:
        shutil.copy2(*deferred)
        copied += 1
    return copied


def run():
    """Offer the import once. Never raises: the service must start anyway."""
    try:
        _run()
    except Exception as exc:  # pylint: disable=broad-except
        _log('failed: {0!r}'.format(exc), xbmc.LOGERROR)


def _run():
    data_path = xbmcvfs.translatePath(DATA_PATH)
    from_path = xbmcvfs.translatePath(FROM_DATA_PATH)

    if os.path.isfile(os.path.join(data_path, MARKER_FILE)):
        return
    if not os.path.isdir(from_path):
        return
    if os.path.isfile(os.path.join(data_path, IN_USE_FILE)):
        # this add-on has been used already, never overwrite its data
        _write_marker(data_path, 'skipped', reason='data folder in use')
        return

    addon = xbmcaddon.Addon(ADDON_ID)
    localize = addon.getLocalizedString
    heading = addon.getAddonInfo('name')
    dialog = xbmcgui.Dialog()

    if not dialog.yesno(heading, localize(STRING_IMPORT_QUESTION)):
        _log('declined by user')
        _write_marker(data_path, 'declined')
        return

    try:
        num_settings = _apply_settings(
            _read_settings(os.path.join(from_path, SETTINGS_FILE))
        )
        num_files = _copy_files(from_path, data_path)
    except Exception as exc:  # pylint: disable=broad-except
        _log('import failed: {0!r}'.format(exc), xbmc.LOGERROR)
        dialog.notification(heading, localize(STRING_IMPORT_FAILED),
                            xbmcgui.NOTIFICATION_ERROR)
        _write_marker(data_path, 'failed', error=repr(exc))
        return

    _log('imported {0} settings and {1} files from {2}'
         .format(num_settings, num_files, from_path))
    _write_marker(data_path, 'imported',
                  settings=num_settings, files=num_files)
    dialog.notification(heading, localize(STRING_IMPORT_DONE))

    if _old_addon_enabled() and dialog.yesno(
            heading, localize(STRING_DISABLE_QUESTION)
    ):
        _jsonrpc('Addons.SetAddonEnabled', addonid=FROM_ADDON_ID, enabled=False)
        _log('disabled {0}'.format(FROM_ADDON_ID))
