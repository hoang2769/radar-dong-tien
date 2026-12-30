"""Gom mục lục bài viết: web/bai/*.json → web/bai/index.json (và bản tiếng Anh). Chạy mỗi lần cập nhật web."""
import json, pathlib

def index(d):
    out = []
    for p in pathlib.Path(d).glob('*.json'):
        if p.name == 'index.json':
            continue
        a = json.loads(p.read_text())
        assert a['slug'] == p.stem and a['body'] and a['title'], p
        out.append({k: a.get(k) for k in ('slug', 'title', 'sum', 'type', 'coin', 'date', 'min', 'pin')})
    out.sort(key=lambda a: (a['date'], a.get('pin') or 0, a['slug']), reverse=True)
    return out

if __name__ == '__main__':
    root = pathlib.Path(__file__).parent / 'web/bai'
    for d in (root, root / 'en'):
        if d.is_dir():
            L = index(d)
            (d / 'index.json').write_text(json.dumps(L, ensure_ascii=False, separators=(',', ':')))
            print(d.name, len(L), 'bài')
