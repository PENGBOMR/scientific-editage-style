# Scientific Writing Skill V3.1 — 保护性润色升级

版本定位：保留 V3 全部编辑决策、L1/L2/L3、严格 AI 式表达审查及 Word 原生修订。

A 类语料来自 **13 份 Word 专业润色稿**。

新增硬门禁：**不改变原稿字体、字号、颜色、段前后间距、行距、缩进、分节与页边距；不改变公式、图片、表格、标题作者与引文域。只在原 DOCX 中进行经授权的局部文字更替。**

安全 API：`from scripts.format_protection import audit_pair`（以脚本模式运行时可直接在 scripts 路径 import）；独立 CLI `python scripts/format_protection.py`。

测试：
```bash
python scripts/test_micro_redline.py
python scripts/test_format_protection.py
python scripts/test_v3.py
```

XML 门禁成功仍需实际 Word/LibreOffice 渲染与逐页视觉检查。少量文字变长可能自然改变分页，不能据此私自缩小字号或行距。
