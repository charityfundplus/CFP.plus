"""Adapter HUB69/Gateway3.0/Backend/Website/Link Mẫu/Diễn Đàn: interface + dry-run.
Mặc định tắt + dry_run, KHÔNG gọi mạng. Bật thật cần 505 duyệt + URL/credential qua env."""
from dataclasses import dataclass

@dataclass
class AdapterResult:
    adapter: str; action: str; dry_run: bool; sent: bool; detail: str

class BaseAdapter:
    name = "base"
    def __init__(self, cfg):
        self.enabled = bool(cfg.get("enabled")); self.dry_run = bool(cfg.get("dry_run", True))
        self.url = cfg.get("url", "")
    def publish(self, action, payload):
        if self.dry_run or not self.enabled:
            return AdapterResult(self.name, action, True, False,
                                 f"dry-run: không gọi mạng, payload keys={sorted(payload)}")
        raise RuntimeError(f"{self.name}: bật thật cần phê duyệt 505 và triển khai HTTP riêng")

class Hub69Adapter(BaseAdapter): name = "hub69"
class Gateway30Adapter(BaseAdapter): name = "gateway30"
class BackendAdapter(BaseAdapter): name = "backend"
class WebsiteAdapter(BaseAdapter): name = "website"
class LinkMauAdapter(BaseAdapter): name = "link_mau"
class DienDanAdapter(BaseAdapter): name = "dien_dan"

def build_adapters(cfg):
    a = cfg["adapters"]
    return {"hub69": Hub69Adapter(a["hub69"]), "gateway30": Gateway30Adapter(a["gateway30"]),
            "backend": BackendAdapter(a["backend"]), "website": WebsiteAdapter(a["website"]),
            "link_mau": LinkMauAdapter(a["link_mau"]), "dien_dan": DienDanAdapter(a["dien_dan"])}
