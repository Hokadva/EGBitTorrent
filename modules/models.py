"""File that include database manager"""
import os
import sqlite3


class TorrentModel:
    """Torrent + settings database manager"""
    def __init__(self, db_path):
        """class initialization"""
        self._db_path = db_path
        os.makedirs(os.path.dirname(self._db_path), exist_ok=True)
        self._connection = sqlite3.connect(db_path)
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        """Create db file with tables:
        torrent history - history of downloading, active_torrents -
        downloading, seeding, ... (torrent that wasn't removed),
        traffic - traffic_history, groups - groups name,
        torrent_groups - groups + torrents relate table,
        settings - settings"""
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS torrent_history (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                save_path TEXT NOT NULL,
                added_at TEXT NOT NULL,
                status TEXT NOT NULL,
                finished_at TEXT,
                removed_at TEXT,
                error_message TEXT
            )
        """)
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS active_torrents (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                source BLOB NOT NULL,
                save_path TEXT NOT NULL,
                paused INTEGER NOT NULL DEFAULT 0
            )
        """)
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS traffic (
                id TEXT PRIMARY KEY,
                downloaded INTEGER NOT NULL DEFAULT 0,
                uploaded INTEGER NOT NULL DEFAULT 0
            )
        """)
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS groups (
                id INTEGER PRIMARY KEY,
                text TEXT NOT NULL UNIQUE
            )
        """)
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS torrent_groups (
                group_id INTEGER NOT NULL,
                torrent_id TEXT NOT NULL,
                PRIMARY KEY (group_id, torrent_id),
                FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE,
                FOREIGN KEY (torrent_id) REFERENCES active_torrents(id)
                ON DELETE CASCADE
            )
        """)
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        self._connection.commit()

    def get_traffic(self, torrent_id) -> tuple[int, int]:
        """
        Return traffic record
        """
        row = self._connection.execute(
            "SELECT downloaded, uploaded FROM traffic WHERE id=?",
            (torrent_id,)).fetchone()
        return row or (0, 0)

    def get_setting(self, key, default=None) -> str:
        """
        return setting record
        """
        row = self._connection.execute(
            "SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def get_all_settings(self) -> dict:
        """
        return all settings
        """
        rows = self._connection.execute(
            "SELECT key, value FROM settings").fetchall()

        return {row[0]: row[1] for row in rows}

    def set_setting(self, key, value):
        """
        set setting
        """
        with self._connection:
            self._connection.execute(
                "INSERT OR REPLACE INTO settings VALUES (?,?)",
                (key, str(value)))

    def set_settings(self, settings: dict):
        """
        set all settings
        """
        with self._connection:
            for key, value in settings.items():
                self._connection.execute(
                    "INSERT OR REPLACE INTO settings VALUES (?,?)",
                    (key, str(value)))

    def _get_group_id(self, group_name: str) -> int:
        """
        return group id
        """
        return self._connection.execute("""
            SELECT id FROM groups WHERE text = ?
        """, (group_name, )).fetchone()[0]

    def get_group(self, group_name: str) -> list:
        """
        return group
        """
        group_id = self._get_group_id(group_name)
        return [row[0] for row in self._connection.execute("""
            SELECT torrent_id FROM torrent_groups WHERE group_id=?
        """, (group_id, )).fetchall()]

    def create_group(self, group_name: str):
        """
        create group
        """
        self._connection.execute(
            "INSERT OR IGNORE INTO groups (text) VALUES (?)",
            (group_name,),
        )
        self._connection.commit()

    def remove_group(self, group_name: str):
        """
        remove group
        """
        self._connection.execute(
            "DELETE FROM groups WHERE text = ?", (group_name, )
        )
        self._connection.commit()

    def get_groups_map(self) -> dict:
        """return records like group - torrent"""
        rows = self._connection.execute("""
            SELECT g.text, tg.torrent_id
            FROM groups g
            LEFT JOIN torrent_groups tg ON tg.group_id = g.id
            ORDER BY g.text
        """).fetchall()

        result: dict[str, list[str]] = {}
        for group_name, torrent_id in rows:
            result.setdefault(group_name, [])
            if torrent_id is not None:
                result[group_name].append(torrent_id)
        return result

    def get_groups(self):
        """return groups name"""
        return [row[0] for row in self._connection.execute("""
            SELECT text FROM groups
        """).fetchall()]

    def remove_link(self, group_name: str, torrent_id: str):
        """remove relation group - torrent"""
        group_id = self._get_group_id(group_name)
        self._connection.execute("""
            DELETE FROM torrent_groups WHERE (group_id = ? AND
            torrent_id = ?)
        """, (group_id, torrent_id))
        self._connection.commit()

    def create_link(self, group_name: str, torrent_id: str) -> bool:
        """create relation group - torrent"""
        group_id = self._get_group_id(group_name)
        if group_id is None:
            return False
        cur = self._connection.execute(
            """INSERT OR IGNORE INTO
            torrent_groups(group_id, torrent_id) VALUES (?, ?)""",
            (group_id, torrent_id),
        )
        self._connection.commit()
        return cur.rowcount > 0

    def set_traffic(self, torrent_id, downloaded, uploaded):
        """set new traffic values"""
        with self._connection:
            self._connection.execute(
                "INSERT OR REPLACE INTO traffic VALUES (?,?,?)",
                (torrent_id, int(downloaded), int(uploaded)))

    def total_traffic(self) -> tuple[int, int]:
        """return traffic values"""
        row = self._connection.execute(
            "SELECT COALESCE(SUM(downloaded),0), COALESCE(SUM(uploaded),0) "
            "FROM traffic").fetchone()
        return row[0], row[1]

    def save_active(
            self, torrent_id: str, kind: str,
            source: str, save_path: str, paused: bool):
        """save active torrents"""
        with self._connection:
            self._connection.execute("""
                INSERT INTO active_torrents
                (id, kind, source, save_path, paused)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    kind=excluded.kind,
                    source=excluded.source,
                    save_path=excluded.save_path,
                    paused=excluded.paused
            """, (torrent_id, kind, source, save_path, int(paused)))

    def set_active_source(self, torrent_id: str, kind: str, source: str):
        """set active source"""
        with self._connection:
            self._connection.execute(
                "UPDATE active_torrents SET kind=?, source=? WHERE id=?",
                (kind, source, torrent_id))

    def set_active_paused(self, torrent_id: str, paused: bool):
        """set active paused torrents"""
        with self._connection:
            self._connection.execute(
                "UPDATE active_torrents SET paused=? WHERE id=?",
                (int(paused), torrent_id))

    def remove_active(self, torrent_id: str):
        """remove torrent from active list"""
        with self._connection:
            self._connection.execute(
                "DELETE FROM active_torrents WHERE id=?", (torrent_id,))

    def get_active(self):
        """return active torrents list"""
        return self._connection.execute(
            "SELECT id, kind, source, save_path, paused "
            "FROM active_torrents").fetchall()

    def add_history_record(
            self, torrent_id: str, name: str, size_bytes: int, save_path: str,
            added_at: str, status: str, finished_at: str = None,
            removed_at: str = None, error_message: str = None):
        """create new record to history table"""
        with self._connection:
            self._connection.execute("""
                INSERT OR REPLACE INTO torrent_history
                (id, name, size_bytes, save_path, added_at, status,
                finished_at, removed_at, error_message) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (torrent_id, name, size_bytes, save_path, added_at,
                  status, finished_at, removed_at, error_message))

    def get_history(self):
        """return history"""
        cursor = self._connection.execute("""
            SELECT id, name, size_bytes, save_path, added_at, status,
            finished_at, removed_at, error_message FROM torrent_history
            ORDER BY added_at DESC
        """)
        return cursor.fetchall()

    def clear_history(self):
        """clear torrent history"""
        with self._connection:
            self._connection.execute("DELETE FROM torrent_history")

    def remove_elements(self, torrent_id: str):
        """remove torrent from history by id"""
        with self._connection:
            self._connection.execute("""
                DELETE FROM torrent_history WHERE id = ?
            """, (torrent_id, ))

    @property
    def total_remove(self) -> int:
        """return count of total removed torrent"""
        cursor = self._connection.execute("""
            SELECT COUNT(*) FROM torrent_history
            WHERE status='removed'
        """)
        return cursor.fetchall()[0][0]

    @property
    def total_records(self) -> int:
        """return total of torrent from history"""
        cursor = self._connection.execute(
            "SELECT COUNT(*) FROM torrent_history")
        return cursor.fetchall()[0][0]

    def close(self):
        """close db"""
        self._connection.close()
