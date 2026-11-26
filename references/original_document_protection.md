# 原稿保护协议 | Original-document protection (V2.1 / V3.1)

**强制规则：语言精修只能改写经过同意的文本。原始 Word 文档是绝对排版母版。**

## 无权修改的对象

- 字符：中西文字体、字号、字重、颜色、上下标、字符间距、字距、突出显示、大小写排版属性等 (`w:rPr`, `word/styles.xml`, `word/fontTable.xml`, theme)。
- 段落：前后间距、固定/多倍行距、换行/分页控制、缩进、对齐、制表位、列表、段落样式、标题层级 (`w:pPr`, `word/numbering.xml`)。
- 页面：页边距、分栏、纸张、方向、节、页眉页脚、页码、水印、分节符 (`w:sectPr` 和关联包)。
- 科学对象：图片/绘图/嵌入对象、公式及上下标、表格网格与单元格、EndNote/Zotero 域、超链接、批注、书签、题注、脚注、参考文献字段、作者与单位。
- 文档结构：不得擅自增加、删除或重排段落与章节，不得改动原作者标题页。

## 修改步骤

1. 以原 DOCX 作为只读输入；先只产生上下文支持的 `before` → `after` 编辑提案。
2. 避开公式、脚注域、引用域、具有不同字符格式的跨-run 区域和无法安全寻址的复杂 XML。无法确定的文本留作人工处理，不要重排“修复”。
3. 在原始 DOCX 的 `word/document.xml` 中原地写入文本 run 的原生 Word 插入与删除修订；新字符继承对应源 run 的格式。不得对全文使用 `python-docx` 重建，亦不得重写 style/section/body properties。
4. 输出 tracked 和 clean 之后，`scripts/format_protection.py` 或 `audit_pair` 要求：
   - DOCX 包含的原始文件部件一项不少一项不多；除 `document.xml` 与 `settings.xml` 修订开关外，全部部件内容不变；
   - 保留 `w:pPr`, `w:sectPr`、表格、图片、公式、引用域、标题层级及其他非纯文本 OOXML 结构；
   - 文字未改部分的字体/直接格式保持一致；新插入文字继承附近允许编辑的源格式；
   - tracked 的拒绝修订投影复原源文本及其格式，接受修订投影与 clean 一致；
   - 任何非空原段落不得被清空，正文段落数量不能变化。
5. 检查结果是 `PASS` 才可继续渲染；`BLOCK` 不交付，恢复源文件，标记问题。随后逐页视觉审查。

## 运行命令

```bash
python scripts/format_protection.py manuscript.docx output/clean.docx --out output/format_clean.json
python scripts/format_protection.py manuscript.docx output/tracked.docx --tracked --out output/format_tracked.json
python scripts/test_format_protection.py
```

**不能保证的事情：**润色文本的字符数量改变后，Word 自身重新分页/自动换行可能变化；这不代表程序改了任何排版属性。不同 Word/LibreOffice 版本也可能渲染不同。请勿向用户承诺像素级页面恒定。
