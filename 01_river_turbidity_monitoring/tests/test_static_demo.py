"""检查已构建的 GitHub Pages，确保离线预览和单独下载的数据一致。"""

import json

from scripts.build_static_demo import DOCS, PAGE, verify_site
from scripts.download_real import sources


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_pages_assets_and_embedded_data():
    verify_site()
    assert (DOCS / ".nojekyll").is_file()
    html = (PAGE / "index.html").read_text(encoding="utf-8")
    payload = html.split('<script id="dataset" type="application/json">')[1].split("</script>")[0]
    assert json.loads(payload) == read_json(PAGE / "data.json")
    for mode in ("real", "gradient", "video", "upload"):
        assert f'href="#{mode}"' in html


def test_static_downloads_and_series():
    data = read_json(PAGE / "data.json")
    assert [r["photo"] for r in data["real"]] == sources()
    assert [r["grade"] for r in data["gradient"]] == [1, 2, 3, 4, 5]
    for row in data["real"] + data["gradient"]:
        download = read_json(PAGE / row["download"])
        assert download.pop("runtime") == data["runtime"]
        assert download == {k: v for k, v in row.items() if k not in ("images", "download")}
    video = data["video"]
    report = read_json(PAGE / video["download"])
    assert [r["time_s"] for r in video["records"]] == list(range(10))
    assert report["records"] == [
        {k: v for k, v in row.items() if k != "images"} for row in video["records"]
    ]
    assert (
        max(report["records"], key=lambda r: r["turbidity_score"])["index"] == video["peak_index"]
    )
