# -*- coding: utf-8 -*-
"""[INPUT] 临时目录里的假 爆款选题-*.json + adopted.json
[OUTPUT] 断言结果（退出码 0 = 通过）
[POS] viral_history 去重规则的回归测试：跨周历史排除、当天不排除、已采纳永久排除、链接归一
[PROTOCOL] 变更时更新此头部，然后检查 AGENTS.md
"""
import json
import tempfile
from pathlib import Path

from viral_history import normalize_link, past_viral_links, adopted_links, seen_links

assert normalize_link("https://www.youtube.com/watch?v=AbC_12345&t=9s") == normalize_link("https://youtu.be/AbC_12345")
assert normalize_link("https://x.com/a/status/123?x=1") == "x:123"
assert normalize_link("https://twitter.com/b/status/123") == "x:123"
assert normalize_link("https://www.zhihu.com/question/111/answer/222?utm=1") == "zhihu:answer:111:222"
assert normalize_link("https://zhuanlan.zhihu.com/p/999?utm=1") == "zhihu:article:999"

with tempfile.TemporaryDirectory() as td:
    base = Path(td)
    (base / "爆款选题-2026-12-24.json").write_text(json.dumps({"items": [
        {"link": "https://www.youtube.com/watch?v=AAAAAA1111"},
        {"link": "https://x.com/someone/status/555"},
        {"link": "https://www.zhihu.com/question/9/answer/8?utm_source=x"},
    ]}), encoding="utf-8")
    (base / "爆款选题-2026-12-31.json").write_text(json.dumps({"items": [
        {"link": "https://www.youtube.com/watch?v=TODAY00001"},
    ]}), encoding="utf-8")
    (base / "adopted.json").write_text(json.dumps({
        "k1": {"section": "viral", "link": "https://youtu.be/ADOPT00001?t=3"},
        "k2": {"section": "ai", "link": "https://www.youtube.com/watch?v=NOTVIRAL01"},
    }), encoding="utf-8")
    seen = seen_links(base, "2026-12-31")
    assert "yt:AAAAAA1111" in seen and "x:555" in seen and "zhihu:answer:9:8" in seen
    assert "yt:ADOPT00001" in seen            # 已采纳的也排除
    assert "yt:TODAY00001" not in seen         # 当天文件不算往期
    assert "yt:NOTVIRAL01" not in seen         # 非爆款板块的已采纳不算
    assert "yt:NEWITEM999" not in seen
    # 换一天：12-31 就变成往期了
    seen2 = seen_links(base, "2027-01-04")
    assert "yt:TODAY00001" in seen2
    assert "x:555" in past_viral_links(base, "2027-01-04")
    assert "yt:ADOPT00001" in adopted_links(base)
print("ALL PASS")
