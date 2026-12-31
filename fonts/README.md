# 随包字库｜76 套 `.hwfont`

本目录包括 **70 套奎享转换、3 套 InkCraft 演示、1 套陈墨白补写、2 套理科增强**。转换所用的 `.gfont` 是普通未加密 ZIP，供 InkCraft 读取的 `.hwfont` 是 SQLite。详见[来源、格式与转换](../docs/字库与模板说明.md)。

## 第一次使用

先准备好 Windows 版 InkCraft 2.3.0 环境，断开设备并退出后台服务，再按[安装说明](../docs/适配说明.md)运行适配包的 `一键安装.bat` 和 `自检.bat`。字库安装到 InkCraft 的 `fonts/`。同名异内容的用户字库须保留并核对，不要整目录覆盖。启动后在「笔迹 / 字库」选择书写者，重新排版并预览。

| 想要的效果 | 可以先试 | 汉字覆盖 |
|---|---|---:|
| 楷书、数理化公式 | [理科楷书 · 田英章增强](../examples/STEM_Kai0.png)（`STEM_Kai`） | 10,237 |
| 行书、课堂笔记 | [理科行书 · 陈墨白增强](../examples/STEM_Xing0.png)（`STEM_Xing`） | 10,237 |
| 查找较少见的汉字 | 如果梦万国库 | 10,251 |
| 试用演示字库 | `chen_xingshu`、`lin_kaishu`、`su_engineering` | 各 62 |

两套理科字库混合了已有字形，部分符号由程序绘制，笔迹风格可能有差异。可预览 `α β π Ω`、`± × √ ∫ ≈`、`H₂O`、`SO₄²⁻`、`⇌ → ↑ ↓` 等。复杂公式请参考[本地公式速查](../examples/公式速查.html)，复制含 `$...$` 的表达式到正文，检查预览和行距。

查看[逐套字库清单](../docs/字库清单.md)和[7 套旧字库需复核的字](../examples/旧字库需复核.txt)。单点或零长度笔画不一定导致整个字不可用，结构校验通过也不代表每个字都能写得清楚。

## 校验与新增

以下示例假设已安装 Windows Python 3 启动器，在适配包根目录的 PowerShell 运行。第一条只查仓库包；第二条还对照指定安装目录，请替换示例路径。

```powershell
py -3 .\tools\check_pack_fonts.py --pack-only
py -3 .\tools\check_pack_fonts.py --inkcraft 'D:\写字机\inkcraft-windows'
```

[检查工具](../tools/check_pack_fonts.py)对照[字库清单文件](../tests/font_manifest.tsv)核对文件名、大小、摘要、SQLite 库结构和字形统计等。默认不带参数时还会定位已安装的 InkCraft。

另有获授权的 `.gfont` 时，按[转换步骤](../docs/字库与模板说明.md)先用 `--dry-run` 预演。转换时同字形内容保留原文件，差异默认报错；显式 `--overwrite` 或 `--force` 会先在同目录备份再替换。

## 版权

字库设计权利归相应权利人。代码的 MIT 许可不涵盖字库，使用、转换和再分发前请确认授权。
