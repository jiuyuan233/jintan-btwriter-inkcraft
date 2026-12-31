# 金干 BtWriter × InkCraft 适配包

> 让 **金干（JinGan）BtWriter** 写字机在 **InkCraft（墨迹工坊）** 上稳定写中文文章：
> 机型档案、落笔校准、稿纸模板、字库批量转换、行线锚定，配套自检与一键安装。

写这篇文章的目的很简单：这台机器是批量生产的成品，官方软件不好用；而通用开源上位机（InkCraft）
默认不认识它的 Z 轴、原点、纸张和字库格式。本仓库把这些「最后一公里」补齐，全部**实机验证**过。

![示例页面](docs/images/sample_page.png)

*用田英章楷书 + 稿纸模板排出的《古诗三首》（引擎渲染，非实拍）。*

---

## 这套东西解决什么问题

| 问题 | 本仓库的答案 |
|---|---|
| InkCraft 不认识金干 BtWriter | `pack/config/jingan_btwriter.json` 机型档案（步进 Z、左上角原点、X 右 / Y 下） |
| 落笔高度不知道设多少 | 已实机校准 `z_up=0 / z_down=8`，并说明 `$1=255` 的关键作用 |
| 每次都要手调 `$1` | `precheck.py` + `书写前检查.bat / 用完散热.bat / 准备书写并启动.bat` |
| 稿纸 15 行、行距 14mm 对不齐 | `gaozhi_15` 排版预设（190×265、每行 26 字、6mm 字、ruled 贴线） |
| 纸印歪了 / 整页偏移 | 教你怎么用 InkCraft 的「套打对位」两点锚定（`docs/稿纸模板与行线锚定说明.md`） |
| 奎享 `.gfont` 字库 InkCraft 读不了 | **随包 74 套已转换好的字库**（`fonts/`，最多 10251 汉字）+ `convert_gfonts.py` 可继续转 |
| 不知道用哪个字体 | 详见 `fonts/README.md`（楷/行/连笔/明星体清单）；默认用田英章楷书 |

---

## 目录结构
```
jintan-inkcraft-pack/
├── 一键安装.bat                  ← 双击把档案/模板装进本机 InkCraft
├── requirements.txt             ← 单独使用本包工具时的依赖（numpy / pyserial）
├── 自检.bat                      ← 双击跑三项不连机器的自检
├── pack/
│   ├── config/jingan_btwriter.json   机型档案（唯一真源）
│   ├── data/presets/gaozhi_15.json   稿纸 15 行排版预设
│   └── scripts/
│       ├── inkcraft_env.py           定位 InkCraft / 公共路径
│       ├── install_all.py            一键安装（被 .bat 调用）
│       ├── _install_profile.py       并入 default_profiles.json
│       ├── _db_insert.py             写入 app.db 并设为当前机型
│       ├── _adapt_check.py           档案校验 + 坐标映射
│       ├── _e2e_check.py             端到端编译 G-code + 越界拦截
│       ├── _consistency_check.py     全局一致性自检
│       ├── font_report.py            字库质量报告（导出 CSV）
│       ├── convert_gfonts.py         奎享 .gfont → InkCraft .hwfont
│       ├── gfont_to_hwfont.py        转换核心（格式解析 + 坐标映射）
│       └── precheck.py               读写 $1=255（保持 Z 电机）
├── fonts/                        ← **74 套转换好的字库**（见 fonts/README.md）
├── docs/
│   ├── 适配说明.md                   机型档案逐项依据
│   ├── 落笔高度校准结果.md            z_down=8 怎么测出来的
│   ├── 字库与模板说明.md              .gfont 格式逆向 + 批量转换
│   ├── 稿纸模板与行线锚定说明.md       套打对位操作
│   └── 首行对齐说明.md                InkCraft 0 点与字的相对位置
└── .github/workflows/smoke.yml       全新 Windows 自动验证
```

---

## 快速开始（全新 Windows）

### 0. 前提
- Windows 10/11
- [InkCraft](https://github.com/muyangplus/inkcraft) 已解压到本机（例如 `C:\Users\你\Documents\miyu\inkcraft-windows`），
  并已运行过它自带的 `安装Windows环境.bat`（生成 `.venv`）。

### 1. 安装本适配包
把本仓库解压到任意位置，然后：
- **自动找到 InkCraft**：双击 `一键安装.bat`
- **手动指定**：`一键安装.bat "D:\path\to\inkcraft-windows"`，
  或先 `set INKCRAFT_ROOT=D:\path\to\inkcraft-windows`

它会：合并机型档案 → 写入 `app.db` 并设为当前 → 复制稿纸模板 → 环境自检。

### 2. 启动并连接
双击 InkCraft 的 `启动墨迹工坊.bat` → 浏览器打开 `http://127.0.0.1:8765` →
「写字机」里【连接】选 COM3/COM4（CH340）。

### 3. 书写前必须做
| 步骤 | 说明 |
|---|---|
| `$1=255` | Z 电机保持通电，否则弹簧笔架回弹、写不出墨（见 `docs/落笔高度校准结果.md`） |
| 设为 0 点 | 笔移到**第一行第一个字的左上角（字顶，行线上方一个字高）** |
| 外框试跑 | 抬笔沿整页外框走一圈，确认都在纸内 |
| 行线印歪时 | 用「套打对位」两点锚定（`docs/稿纸模板与行线锚定说明.md`） |

> 也可以用 `准备书写并启动.bat`（先设 `$1=255` 再启动 InkCraft）。

---

## 字库：把奎享 `.gfont` 批量转进来

InkCraft 原生**不读** `.gfont`。**本仓库已附带 74 套转换好的字库**（`fonts/*.hwfont`，最多 10251 汉字），
`一键安装.bat` 会自动复制进 InkCraft。如果你还有别的 `.gfont` 想加，用自带转换器：

```powershell
# 单个文件
python pack\scripts\convert_gfonts.py "D:\奎享雕刻\gcodeFonts\田英章楷书_kvenjoy_瑞瑞.gfont" --out-dir "D:\...\inkcraft-windows\fonts"

# 整个目录（70 套）
python pack\scripts\convert_gfonts.py "D:\奎享雕刻\gcodeFonts" --out-dir "D:\...\inkcraft-windows\fonts"
```

转换后重启 InkCraft，在「笔迹/字库」里就能选到。格式细节（zip 容器、码点文件、标志字节、坐标约定）
写在 `docs/字库与模板说明.md`。

**质量报告**：`python pack\scripts\font_report.py --min-cjk 3000 --csv report.csv`
会列出每个字库的汉字数、笔画数、异常字形数。

---

## 自检（不需要写字机）

```powershell
自检.bat
# 或
python pack\scripts\_adapt_check.py
python pack\scripts\_e2e_check.py
python pack\scripts\_consistency_check.py
```

| 脚本 | 验证什么 |
|---|---|
| `_adapt_check.py` | 档案通过 InkCraft schema；页→机器坐标全在工件区；往返误差 0 |
| `_e2e_check.py` | 用 InkCraft 真实编译器生成 G-code；Z 只有抬/落两档；越界被拦截 |
| `_consistency_check.py` | 档案名在 json / default_profiles / app.db 三处一致；DB 无重复、单 active |

---

## 关键参数（实机校准）

| 项 | 值 | 依据 |
|---|---|---|
| 固件 | Grbl_ESP32 1.3a，机型 `BtWriter`，CH340 115200 | `$I` |
| 步数 | `$100/$101=80`，`$102=100` | `$$` |
| 抬笔 / 落笔 | **Z=0 / Z=8**（Z 增大为下压） | 实机 1~9 阶梯测试，Z=8 墨迹最清晰 |
| `$1` | **255**（书写时） | `$1=25` 时 Z 电机停 25ms 断电，弹簧笔尖回弹 → 写不出墨 |
| 原点 | **纸张左上角** | InkCraft 0 点 = 字格顶部，需抬到字顶设 0 |
| 工作区 | 290×290mm | 300mm 台面内缩 10mm |
| 纸张 | 190×265mm，15 行，行距 14mm，每行 26 字，6mm 字 | 实测三点 |

---

## 已验证 / 未验证

**已验证（有证据）**
- 机型档案通过 InkCraft `MachineProfile` 校验
- 页→机器坐标映射、往返误差 0
- 端到端 G-code 生成（426 行、Z 仅 0/8、越界拦截）
- 字库转换 74 套全部 verify=ok；田英章端到端排版《古诗三首》0 缺字
- 实机：Z 方向、Z=8 落笔清晰无连笔、`$1=255` 有效性
- 全新 Windows CI：编译 + G-code 生成 + 模拟非 UTF-8 控制台（见 Actions）

**未验证（需要你的机器）**
- 实机整页书写（字体/坐标/落笔已单独验过，但整页还要现场看）
- 不同批次稿纸的行线一致性（用套打对位解决）
- 除田英章外 73 套字库的实机书写效果

---

## 许可

- 本仓库代码：MIT（见 `LICENSE`）
- 转换出的 `.hwfont` 字库**不包含在本仓库**（版权归原字库作者），只提供转换工具
- InkCraft 本身：Apache-2.0，见其仓库

## 相关链接

- InkCraft：https://github.com/muyangplus/inkcraft
- Grbl_ESP32：https://github.com/bdring/Grbl_Esp32
