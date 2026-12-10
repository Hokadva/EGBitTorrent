"""File that include torrent engine"""
import datetime
import os
import random
import threading
import time
from typing import Dict, List, Optional
from urllib.parse import quote

import libtorrent as lt
from libtorrent import torrent_info

from modules.core import extract_magnet_name, hash_to_hex
from modules.torrent import (DuplicateTorrentError, TorrentFile,
                             TorrentFileInfo, TorrentState)


class TorrentEngine:
    """Torrent engine class, wrap on libtorrent"""
    _STATE_MAP = {
        lt.torrent_status.queued_for_checking: TorrentState.CHECKING,
        lt.torrent_status.checking_files: TorrentState.CHECKING,
        lt.torrent_status.downloading_metadata: TorrentState.METADATA,
        lt.torrent_status.downloading: TorrentState.DOWNLOADING,
        lt.torrent_status.finished: TorrentState.SEEDING,
        lt.torrent_status.seeding: TorrentState.SEEDING,
        lt.torrent_status.allocating: TorrentState.CHECKING,
        lt.torrent_status.checking_resume_data: TorrentState.CHECKING,
    }

    def __init__(
            self, default_save_path: str,
            max_active: int = 3, db=None):
        """class initialization"""
        self._default_savepath = default_save_path
        self.max_active = max_active
        self._db = db

        self._meta_saved = set()
        self._lock = threading.RLock()
        self._session: Optional[lt.session] = None
        self._handles: Dict[str, lt.torrent_handle] = {}
        self._torrents: Dict[str, TorrentFile] = {}
        self._queued: List[str] = []
        self._traffic: Dict[str, list] = {}
        self._last: Dict[str, tuple] = {}
        self._tick = 0

        self._init_session()

    @property
    def default_savepath(self):
        """return default save path"""
        return self._default_savepath

    @default_savepath.setter
    def default_savepath(self, dfsp):
        """set default save path"""
        self._default_savepath = dfsp

    def _init_session(self):
        """session initialization, set settings in libtorrent"""
        self._session = lt.session()
        port = self._pick_port()
        try:
            self._session.apply_settings({
                "user_agent": "EGBitTorrent/1.0",
                "listen_interfaces": f"0.0.0.0:{port}",
                "max_retry_port_bind": 20,
                "enable_dht": True,
                "enable_lsd": True,
                "enable_upnp": True,
                "enable_natpmp": True,
            })
        except Exception as e:
            print(f"apply_settings failed: {e}")

    def _register(
            self, torrent_id: str, handle, name: str,
            save_path: str, start_now: bool):
        """Adds a torrent to a queue or download"""
        with self._lock:
            self._traffic[torrent_id] = list(
                self._db.get_traffic(torrent_id) if self._db else (0, 0))
            self._last[torrent_id] = (0, 0)
            self._handles[torrent_id] = handle

            model = TorrentFile(
                id=torrent_id,
                name=name,
                save_path=save_path,
                state=TorrentState.QUEUED
                if start_now else TorrentState.PAUSED,
            )
            self._torrents[torrent_id] = model

            if not start_now:
                handle.pause()
                return

            self._queued.append(torrent_id)
            self._start_next()

    def add_magnet(self, url: str, save_path=None, start_now: bool = True):
        """Adds a torrent via a magnet link"""
        save_path = save_path or self._default_savepath

        params = lt.parse_magnet_uri(url)
        params.save_path = save_path
        params.flags |= lt.torrent_flags.paused
        params.flags &= ~lt.torrent_flags.auto_managed

        torrent_id = str(params.info_hashes.v1)
        self._duplicate_check(torrent_id)

        with self._lock:
            handle = self._session.add_torrent(params)

        self._register(
            torrent_id, handle, extract_magnet_name(url), save_path, start_now)

        if self._db:
            self._db.save_active(
                torrent_id, "magnet", url, save_path, not start_now)

        return torrent_id

    def get_handle(self, torrent_id: str):
        """return handle"""
        with self._lock:
            return self._handles.get(torrent_id)

    def _duplicate_check(self, torrent_id: str):
        """Handle duplicate torrents"""
        if torrent_id in self._torrents:
            raise DuplicateTorrentError(torrent_id)

    def add_torrent_file(
            self, path, save_path=None, start_now=True, data=None):
        """Create torrent by file"""
        if data is None:
            if not path or not os.path.isfile(path):
                raise FileNotFoundError(f"File not found {path}")
            with open(path, "rb") as f:
                data = f.read()

        save_path = save_path or self._default_savepath
        info = lt.torrent_info(lt.bdecode(data))

        torrent_id = str(info.info_hashes().v1)
        self._duplicate_check(torrent_id)

        params = lt.add_torrent_params()
        params.ti = info
        params.save_path = save_path
        params.flags |= lt.torrent_flags.paused
        params.flags &= ~lt.torrent_flags.auto_managed

        with self._lock:
            handle = self._session.add_torrent(params)

        self._register(torrent_id, handle, name=info.name(),
                       save_path=save_path, start_now=start_now)
        self._meta_saved.add(torrent_id)

        if self._db:
            self._db.save_active(
                torrent_id, "file", data, save_path, not start_now)
        return torrent_id

    def _pick_port(self) -> int:
        """Selects a random listening port"""
        port = self._db.get_setting("listen_port") if self._db else None
        if port is None:
            port = random.randint(49152, 65000)
            if self._db:
                self._db.set_setting("listen_port", port)
        return int(port)

    def _active_count(self) -> int:
        """Counts the number of active downloads"""
        return sum(1 for t in self._torrents.values() if t.is_active)

    def _start_next(self):
        """Launches the next torrent for download"""
        while self._queued and (
              (self._active_count() < self.max_active) or
              (not self.max_active)):
            torrent_id = self._queued.pop(0)
            handle = self._handles.get(torrent_id)
            if handle is None:
                continue

            handle.resume()
            try:
                handle.force_reannounce()
                handle.force_dht_announce()
            except Exception:
                pass

            self._torrents[torrent_id].state = TorrentState.DOWNLOADING

    def _on_torrent_finished(self, torrent_id: str):
        """Completes the download procedure"""
        with self._lock:
            torrent = self._torrents.get(torrent_id)
            if torrent:
                torrent.state = TorrentState.SEEDING
                torrent.finished_at = time.time()

                if not getattr(torrent, "_history_saved", False):
                    torrent._history_saved = True
                    self._on_history(torrent, "completed")

            self._start_next()

    def pause(self, torrent_id: str):
        """Stops torrent download"""
        with self._lock:
            handle = self._handles.get(torrent_id)
            torrent = self._torrents.get(torrent_id)
            if torrent and torrent.state not in (TorrentState.ERROR,
                                                 TorrentState.DOWNLOADING,
                                                 TorrentState.METADATA,
                                                 TorrentState.CHECKING,
                                                 TorrentState.QUEUED):
                return

            if handle:
                handle.unset_flags(lt.torrent_flags.auto_managed)
                handle.pause()

            if torrent:
                torrent.state = TorrentState.PAUSED
                if torrent_id in self._queued:
                    self._queued.remove(torrent_id)

            if self._db:
                self._db.set_active_paused(torrent_id, True)

    def resume(self, torrent_id: str):
        """Resumes the torrent - puts it in the queue, _start_next resolves"""
        with self._lock:
            if torrent_id in self._queued:
                return

            torrent = self._torrents.get(torrent_id)
            if torrent is None or torrent.state == TorrentState.DOWNLOADING:
                return

            if self._db:
                self._db.set_active_paused(torrent_id, False)

            self._queued.append(torrent_id)
            torrent.state = TorrentState.QUEUED
            self._start_next()

    def force_start(self, torrent_id: str):
        """
        It starts the torrent immediately, without waiting
        for the queue and limit."""
        with self._lock:
            torrent = self._torrents.get(torrent_id)
            handle = self._handles.get(torrent_id)
            if torrent is None or handle is None:
                return

            if torrent.state not in (TorrentState.PAUSED, TorrentState.QUEUED,
                                     TorrentState.ERROR, TorrentState.METADATA,
                                     TorrentState.DOWNLOADING):
                return

            if torrent_id in self._queued:
                self._queued.remove(torrent_id)

            handle.unset_flags(lt.torrent_flags.auto_managed)
            handle.resume()
            try:
                handle.force_reannounce()
                handle.force_dht_announce()
            except Exception:
                pass

            torrent.state = TorrentState.DOWNLOADING

            if self._db:
                self._db.set_active_paused(torrent_id, False)

    def remove(self, torrent_id: str, delete_files: bool = False):
        """remove torrent, can work with invalid handle"""
        with self._lock:
            if self._db:
                self._db.remove_active(torrent_id)
                self._meta_saved.discard(torrent_id)

            torrent = self._torrents.get(torrent_id)

            if torrent:
                self._on_history(torrent, "removed")

            handle = self._handles.get(torrent_id)
            if handle is not None:
                try:
                    if handle.is_valid():
                        try:
                            handle.pause()
                        except Exception:
                            pass

                        flags = (
                            lt.options_t.delete_files if delete_files else 0)
                        self._session.remove_torrent(handle, flags)
                except Exception as e:
                    print(f"[remove] error: {e}")

            self._flush_traffic(torrent_id)
            self._traffic.pop(torrent_id, None)
            self._last.pop(torrent_id, None)

            self._handles.pop(torrent_id, None)
            self._torrents.pop(torrent_id, None)
            self._queued = [tid for tid in self._queued if tid != torrent_id]

            self._start_next()

    def restore(self):
        """Restores torrents from the db when the application starts"""
        if not self._db:
            return
        for tid, kind, source, save_path, paused in self._db.get_active():
            try:
                if kind == "magnet":
                    self.add_magnet(source, save_path, start_now=not paused)
                else:
                    self.add_torrent_file(
                        None, save_path, start_now=not paused,
                        data=bytes(source))
            except Exception as e:
                print(f"[restore] {tid}: {e}")

    def move_torrent(self, source_id: str, target_id: str):
        """move torrent in queue"""
        with self._lock:
            if not (
                 source_id in self._torrents and target_id in self._torrents):
                return

            items = list(self._torrents.items())
            source_idx = next(
                nm for nm, (idx, it) in enumerate(items) if idx == source_id)
            target_idx = next(
                nm for nm, (idx, it) in enumerate(items) if idx == target_id)

            item = items.pop(source_idx)
            if source_idx < target_idx:
                target_idx -= 1
            items.insert(target_idx, item)
            self._torrents = dict(items)

    def update(self):
        """update torrents state"""
        with self._lock:
            for torrent_id, handle in list(self._handles.items()):
                torrent = self._torrents.get(torrent_id)
                if torrent is None:
                    continue

                if not handle.is_valid():
                    torrent.state = TorrentState.ERROR
                    torrent.error_message = "Handle invalid"

                    if not getattr(torrent, "_error_history_saved", False):
                        torrent._error_history_saved = True
                        self._on_history(torrent, "error")

                    continue

                try:
                    status = handle.status()

                except Exception as e:
                    torrent.state = TorrentState.ERROR
                    torrent.error_message = f"Error {e}"

                    if not getattr(torrent, "_error_history_saved", False):
                        torrent._error_history_saved = True
                        self._on_history(torrent, "error")

                    continue

                if status.errc and status.errc.value() != 0:
                    torrent.state = TorrentState.ERROR
                    torrent.error_message = status.errc.message()

                    if not getattr(torrent, "_error_history_saved", False):
                        torrent._error_history_saved = True
                        self._on_history(torrent, "error")

                    try:
                        handle.pause()
                    except Exception:
                        pass
                    continue

                download = status.total_payload_download
                upload = status.total_payload_upload
                last_d, last_u = self._last.get(torrent_id, (0, 0))
                if download < last_d:
                    last_d = 0
                if upload < last_u:
                    last_u = 0
                tr = self._traffic.setdefault(torrent_id, [0, 0])
                tr[0] += download - last_d
                tr[1] += upload - last_u
                self._last[torrent_id] = (download, upload)

                torrent.progress = float(status.progress)
                torrent.seeds = status.num_seeds
                torrent.seeds_total = status.num_complete
                torrent.peers = status.num_peers
                torrent.peers_total = status.num_incomplete
                torrent.downloading_rate = status.download_rate
                torrent.upload_rate = status.upload_rate
                torrent.downloading_bytes = status.total_done
                torrent.upload_bytes = status.total_upload

                if status.paused:
                    torrent.state = (TorrentState.QUEUED
                                     if torrent_id in self._queued
                                     else TorrentState.PAUSED)
                elif not status.has_metadata:
                    torrent.state = TorrentState.METADATA
                else:
                    torrent.state = self._STATE_MAP.get(
                        status.state, TorrentState.QUEUED)

                if status.has_metadata and handle.torrent_file():
                    tf = handle.torrent_file()
                    if torrent.name.startswith("magnet:"):
                        torrent.name = tf.name()
                    if torrent.byte_size == 0:
                        torrent.byte_size = tf.total_size()
                    if torrent.files_count == 0:
                        torrent.files_count = tf.num_files()

                    if self._db and torrent_id not in self._meta_saved:
                        try:
                            ct = lt.create_torrent(tf)
                            for t in handle.trackers():
                                ct.add_tracker(t.url, t.tier)
                            data = lt.bencode(ct.generate())
                            self._db.set_active_source(
                                torrent_id, "file", data)
                            self._meta_saved.add(torrent_id)
                        except Exception as e:
                            pass

                if torrent.progress >= 1.0:
                    torrent.downloading_rate = 0
                    if torrent.finished_at is None:
                        self._on_torrent_finished(torrent_id)

            self._tick += 1
            if self._tick % 10 == 0:
                self._flush_traffic()

    def _flush_traffic(self, only_id=None):
        """flush traffic"""
        if not self._db:
            return
        ids = [only_id] if only_id else list(self._traffic)
        for tid in ids:
            download, upload = self._traffic.get(tid, (0, 0))
            self._db.set_traffic(tid, download, upload)

    def torrent_traffic(self, torrent_id):
        """return torrent traffic"""
        with self._lock:
            download, upload = self._traffic.get(torrent_id, (0, 0))
            return download, upload

    def total_traffic(self):
        """return all traffic"""
        with self._lock:
            self._flush_traffic()
        return self._db.total_traffic() if self._db else (0, 0)

    def get_all_torrents(self) -> List[TorrentFile]:
        """return all active torrents"""
        with self._lock:
            return list(self._torrents.values())

    def get(self, torrent_id: str) -> Optional[TorrentFile]:
        """return torrent by id"""
        with self._lock:
            return self._torrents.get(torrent_id)

    def get_metadata(self, torrent_id: str):
        """Returns lt.torrent_info for the torrent if metadata is received"""
        with self._lock:
            handle = self._handles.get(torrent_id)
            if not handle:
                return None
            if not handle.has_metadata():
                return None
            return handle.torrent_file()

    def export_torrent(self, metadata, path):
        """export torrent"""
        ct = lt.create_torrent(metadata)
        data = ct.generate()
        with open(path, "wb") as f:
            f.write(lt.bencode(data))

    def get_files(self, torrent_id: str) -> List[TorrentFileInfo]:
        """return torrent files"""
        with self._lock:
            handle = self._handles.get(torrent_id)
            if handle is None or not handle.is_valid():
                return []

            if not handle.status().has_metadata:
                return []

            torrent_file = handle.torrent_file()
            if torrent_file is None:
                return []

            storage = torrent_file.files()
            priorities = handle.file_priorities()
            result = []

            for idx in range(storage.num_files()):
                result.append(
                    TorrentFileInfo(
                        index=idx,
                        path=storage.file_path(idx),
                        size_bytes=storage.file_size(idx),
                        progress=handle.file_progress([idx])[0] /
                        max(storage.file_size(idx), 1),
                        priority=priorities[idx]
                        if idx < len(priorities) else 4
                    )
                )

            return result

    def build_magnet(self, torrent_id: str) -> str:
        """Collects the magnet link from the info hash and the name"""
        torrent = self.get(torrent_id)
        if not torrent:
            return ""

        info = self.get_metadata(torrent_id)

        if info is not None:
            return self.magnet_from_info(info)

        raw = getattr(
            torrent, "infohash", "") or getattr(torrent, "info_hash", "")
        ih = hash_to_hex(raw) if raw else ""
        if not ih or len(ih) != 40:
            return ""

        name = quote(torrent.name or "", safe="")
        return f"magnet:?xt=urn:btih:{ih}" + (f"&dn={name}" if name else "")

    def magnet_from_info(self, info) -> str:
        """Generate magnet link from torrent info"""
        parts = []

        if hasattr(info, "info_hashes"):
            hashes = info.info_hashes()
            v1 = getattr(hashes, "v1", None)
            v2 = getattr(hashes, "v2", None)
            if v1 is not None:
                parts.append(f"xt=urn:btih:{hash_to_hex(v1)}")
            if v2 is not None and not parts:
                parts.append(f"xt=urn:btmh:1220{hash_to_hex(v2)}")
        else:
            parts.append(f"xt=urn:btih:{hash_to_hex(info.info_hash())}")

        if not parts:
            return ""
        dn = quote(info.name() or "", safe="")
        return "magnet:?" + "&".join(parts) + (f"&dn={dn}" if dn else "")

    def _dht_nodes(self) -> int:
        """dht nodes"""
        try:
            return self._session.status().dht_nodes
        except Exception:
            return 0

    def set_max_active(self, num: int):
        """set max downloading torrents"""
        with self._lock:
            self.max_active = num
            self._start_next()

    def _apply_limit(self, key: str, value: int):
        """apply limit in session"""
        value = max(int(value), 0)
        if value > 2**31 - 1:
            value = 2**31 - 1
        with self._lock:
            self._session.apply_settings({key: value})

    def set_download_limit(self, bytes_per_sec: int):
        """set downloading limit"""
        self._apply_limit("download_rate_limit", bytes_per_sec)

    def set_upload_limit(self, bytes_per_sec: int):
        """set uploading limit"""
        self._apply_limit("upload_rate_limit", bytes_per_sec)

    def get_torrent_info(self, torrent: TorrentFile = None) -> torrent_info:
        """return torrent info by torrent file"""
        return lt.torrent_info(torrent)

    def get_files(self, torrent_id: str) -> list:
        """return torrent files"""
        with self._lock:
            handle = self._handles.get(torrent_id)
            if not handle or not handle.is_valid():
                return []

            if not handle.status().has_metadata:
                return []

            torrent_file = handle.torrent_file()
            if torrent_file is None:
                return []

            storage = torrent_file.files()
            progress_array = handle.file_progress()

            result = []
            for idx in range(storage.num_files()):
                file_size = storage.file_size(idx)
                downloaded = progress_array[idx]
                progress = downloaded / file_size if file_size > 0 else 0.0

                result.append({
                    "name": storage.file_path(idx),
                    "size": file_size,
                    "progress": progress,
                })
            return result

    def _on_history(self, torrent, status):
        """add new record in history db"""
        now = datetime.datetime.now().isoformat()
        added_iso = datetime.datetime.fromtimestamp(
            torrent.added_at).isoformat()

        finished_iso = now if status == "completed" else None
        removed_iso = now if status == "removed" else None

        self._db.add_history_record(
            torrent_id=torrent.id,
            name=torrent.name,
            size_bytes=torrent.byte_size,
            save_path=torrent.save_path,
            added_at=added_iso,
            status=status,
            finished_at=finished_iso,
            removed_at=removed_iso,
            error_message=torrent.error_message
        )

    def shutdown(self):
        """careful shutdown libtorrent"""
        with self._lock:
            self._flush_traffic()
            try:
                self._session.pause()
            except Exception:
                pass
            self._handles.clear()
            self._torrents.clear()
            self._queued.clear()
