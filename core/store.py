"""Lớp lưu trữ: Google Drive thật, hoặc một thư mục trên máy (chế độ chạy thử).

Cả hai dùng chung cách gọi theo "đường dẫn" dạng list, ví dụ ["TAI", "LA553", "03_Video_tho"].
"""
import io
import json
import os
import shutil
import threading
import time

FOLDER_MIME = "application/vnd.google-apps.folder"


class LocalStore:
    """Lưu vào một thư mục trên máy, cấu trúc giống hệt trên Drive."""

    kind = "local"

    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.root_name = os.path.basename(self.root)
        os.makedirs(self.root, exist_ok=True)

    def _p(self, path):
        return os.path.join(self.root, *path)

    def ensure(self, path):
        os.makedirs(self._p(path), exist_ok=True)

    def list(self, path, folders=None):
        d = self._p(path)
        if not os.path.isdir(d):
            return []
        out = []
        for n in sorted(os.listdir(d)):
            full = os.path.join(d, n)
            is_dir = os.path.isdir(full)
            if folders is not None and is_dir != folders:
                continue
            out.append({"name": n, "id": full, "folder": is_dir,
                        "modified": os.path.getmtime(full),
                        "size": 0 if is_dir else os.path.getsize(full)})
        return out

    def exists(self, path):
        return os.path.exists(self._p(path))

    def download(self, path, dest):
        shutil.copyfile(self._p(path), dest + ".dang_tai")
        os.replace(dest + ".dang_tai", dest)
        return dest

    def upload(self, local_file, path, name=None):
        self.ensure(path)
        target = os.path.join(self._p(path), name or os.path.basename(local_file))
        shutil.copyfile(local_file, target)
        return target

    def upload_bytes(self, data, path, name):
        self.ensure(path)
        with open(os.path.join(self._p(path), name), "wb") as f:
            f.write(data)

    def read_text(self, path, default=None):
        p = self._p(path)
        if not os.path.isfile(p):
            return default
        with open(p, encoding="utf-8") as f:
            return f.read()

    def write_text(self, path, text):
        self.ensure(path[:-1])
        with open(self._p(path), "w", encoding="utf-8") as f:
            f.write(text)

    def rename(self, path, new_name):
        os.rename(self._p(path), os.path.join(self._p(path[:-1]), new_name))

    def link(self, path):
        return "file:///" + self._p(path).replace("\\", "/")


class DriveStore:
    """Làm việc với Google Drive của anh, mọi thứ nằm trong một thư mục gốc."""

    kind = "drive"

    def __init__(self, service, root_name):
        self.svc = service
        self._ids = {}
        # Thư viện Google không chạy an toàn khi nhiều luồng gọi cùng lúc -> gọi lần lượt
        self._api = threading.RLock()
        self.root_name = root_name
        self.root_id = self._find_or_create(root_name, "root")

    # ---- tìm / tạo thư mục ----
    def _q(self, q, fields="files(id,name,mimeType,modifiedTime,size)"):
        with self._api:
            return self._q_unlocked(q, fields)

    def _q_unlocked(self, q, fields):
        res, token = [], None
        while True:
            r = self.svc.files().list(q=q, fields="nextPageToken," + fields, pageSize=1000,
                                      pageToken=token, supportsAllDrives=True,
                                      includeItemsFromAllDrives=True).execute()
            res += r.get("files", [])
            token = r.get("nextPageToken")
            if not token:
                return res

    @staticmethod
    def _esc(name):
        return name.replace("\\", "\\\\").replace("'", "\\'")

    def _child(self, name, parent):
        r = self._q(f"name = '{self._esc(name)}' and '{parent}' in parents and trashed = false")
        return r[0] if r else None

    def _find_or_create(self, name, parent):
        with self._api:
            f = self._child(name, parent)
            if f:
                return f["id"]
            meta = {"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}
            return self.svc.files().create(body=meta, fields="id", supportsAllDrives=True).execute()["id"]

    def _id(self, path, create=False):
        key = tuple(path)
        if key in self._ids:
            return self._ids[key]
        parent = self.root_id
        for i, name in enumerate(path):
            sub = tuple(path[: i + 1])
            if sub in self._ids:
                parent = self._ids[sub]
                continue
            if create:
                fid = self._find_or_create(name, parent)
            else:
                f = self._child(name, parent)
                fid = f["id"] if f else None
            if not fid:
                return None
            self._ids[sub] = fid
            parent = fid
        return parent

    def ensure(self, path):
        return self._id(path, create=True)

    def list(self, path, folders=None):
        fid = self._id(path)
        if not fid:
            return []
        q = f"'{fid}' in parents and trashed = false"
        if folders is True:
            q += f" and mimeType = '{FOLDER_MIME}'"
        elif folders is False:
            q += f" and mimeType != '{FOLDER_MIME}'"
        out = []
        for f in self._q(q):
            out.append({"name": f["name"], "id": f["id"], "folder": f["mimeType"] == FOLDER_MIME,
                        "modified": f.get("modifiedTime"), "size": int(f.get("size", 0) or 0)})
        return sorted(out, key=lambda x: x["name"])

    def exists(self, path):
        return self._id(path) is not None

    def download(self, path, dest):
        from googleapiclient.http import MediaIoBaseDownload
        fid = self._id(path)
        if not fid:
            raise FileNotFoundError("/".join(path))
        tmp = dest + ".dang_tai"
        try:
            with self._api, open(tmp, "wb") as fh:
                req = self.svc.files().get_media(fileId=fid, supportsAllDrives=True)
                dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
                done = False
                while not done:
                    _, done = dl.next_chunk()
            os.replace(tmp, dest)  # chỉ lưu khi tải trọn vẹn
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return dest

    def _put(self, media, path, name):
        parent = self.ensure(path)
        with self._api:
            existing = self._child(name, parent)
            if existing:  # ghi đè, giữ nguyên link
                return self.svc.files().update(fileId=existing["id"], media_body=media,
                                               supportsAllDrives=True).execute()
            return self.svc.files().create(body={"name": name, "parents": [parent]}, media_body=media,
                                           fields="id", supportsAllDrives=True).execute()

    def upload(self, local_file, path, name=None):
        from googleapiclient.http import MediaFileUpload
        name = name or os.path.basename(local_file)
        return self._put(MediaFileUpload(local_file, resumable=True), path, name)

    def upload_bytes(self, data, path, name):
        from googleapiclient.http import MediaIoBaseUpload
        import mimetypes
        mt = mimetypes.guess_type(name)[0] or "application/octet-stream"
        return self._put(MediaIoBaseUpload(io.BytesIO(data), mimetype=mt, resumable=False), path, name)

    def read_text(self, path, default=None):
        fid = self._id(path)
        if not fid:
            return default
        with self._api:
            data = self.svc.files().get_media(fileId=fid, supportsAllDrives=True).execute()
        return data.decode("utf-8")

    def write_text(self, path, text):
        self.upload_bytes(text.encode("utf-8"), path[:-1], path[-1])
        self._ids.pop(tuple(path), None)

    def rename(self, path, new_name):
        fid = self._id(path)
        with self._api:
            self.svc.files().update(fileId=fid, body={"name": new_name}, supportsAllDrives=True).execute()
        self._ids.pop(tuple(path), None)

    def link(self, path):
        fid = self._id(path)
        return f"https://drive.google.com/drive/folders/{fid}" if fid else ""


SCOPES = ["https://www.googleapis.com/auth/drive"]


def drive_service(base_dir):
    """Đăng nhập Google lần đầu (mở trình duyệt), các lần sau dùng token.json."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    cred_file = os.path.join(base_dir, "credentials.json")
    token_file = os.path.join(base_dir, "token.json")
    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(cred_file):
                raise RuntimeError("Chưa có file credentials.json (xem HUONG_DAN.md, mục Kết nối Google Drive)")
            if os.environ.get("SERVER"):  # server không có trình duyệt để đăng nhập Google
                raise RuntimeError("Server chưa có token.json còn hạn. Đăng nhập Google trên máy tính trước, "
                                   "rồi vào Cài đặt tải lên credentials.json và token.json (xem DEPLOY.md)")
            creds = InstalledAppFlow.from_client_secrets_file(cred_file, SCOPES).run_local_server(port=0)
        with open(token_file, "w") as f:
            f.write(creds.to_json())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def make_store(cfg, base_dir):
    if cfg.get("storage") == "drive":
        return DriveStore(drive_service(base_dir), cfg.get("drive_root", "ADS-AO-THAI"))
    return LocalStore(os.path.join(base_dir, cfg.get("local_root", "du_lieu_thu")))
