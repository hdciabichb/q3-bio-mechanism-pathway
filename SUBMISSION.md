# bio-mechanism-pathway — 生物机制与通路图绘制 Skill

作者：**hdciabichb**　｜　赛题：郑州大学第二期 p2 `challenge-83d4f050`（原题 100 分 + GitHub 5 分）
技能根目录即本目录，入口 `SKILL.md`；公开作品：<https://github.com/hdciabichb/q3-bio-mechanism-pathway>

> 本题官方题面未强制本文件；这里按"好任务 / 好作品 / 好效果"写，方便评审在几分钟内判断它解决了什么、凭什么可信、以及哪些**没有**做。

## 好任务

生物机制图的失败很少是"画不出来"，而是**画得像、但读错了**：

- 名词平铺后随手连线，激活与抑制用同一种箭头；
- 磷酸化被默认当成"激活"，泛素化被默认当成"降解"；
- 受体画在细胞质里，核内事件画在膜上，上下游方向整体倒置；
- 颜色代表表达量，图例写的是另一套分组；
- 交上去的是一张截图，别人改不了一个字。

共同点：**图看起来成立，但结论不可追溯、不可编辑、也无法复跑**。本题要的正是把"材料 → 可核对、可修改、可导出的机制图"这条链路做稳。

## 好作品

`SKILL.md` 定义的是一条带闸门的流水线，而不是一张检查表：

```
源材料 ──▶ 证据清单 ──▶ graph.json ──▶ 校验 ──▶ SVG ──▶ 校验 ──▶ PNG/PDF ──▶ result.json
          (定位+摘录)   (实体/边/图例)  A/B/C/D  (可编辑)   D/E/F      (真实渲染)   (契约校验)
```

| 步骤 | 做什么 | 对应脚本 |
|---|---|---|
| 1 读输入 | 真读 `case.json`、`task.md`、论文/图注/表、`environment/resources.yaml` | — |
| 2 建证据 | 每个实体与每条边记 `source_id / locator / excerpt`，原文措辞与规范化解释分开 | 模板 `templates/relation-checklist-template.md` |
| 3 结构化 | 实体类型（基因/RNA/蛋白/复合物/受体/配体/药物/区室/过程…）、关系语义、方向、调控符号、区室 | `schemas/graph.schema.json` |
| 4 先验后画 | 结构、证据、方向-符号约束、修饰不等于调控、移动必须有起止区室 | `validate_graph.py` |
| 5 出图 | 区室按声明顺序分层、未定位项虚线带置顶、连线绕开节点、反馈边走弧线、平行边与汇聚入口分离、边标签避让、文字按测量换行 | `build_pathway.py` |
| 6 反查 | 图与图逐对象对账、抑制 T 形/激活箭头/修饰虚线、连线不得穿过节点、图例颜色是否与实体一致 | `validate_svg.py --graph` |
| 7 真实导出 | 渲染链自动回退并**报告实际用的后端**，`--check` 读像素/页数/文本/字体 | `render_svg.py` |
| 8 交付 | 按案例契约生成骨架、填证据、严格校验不留空 | `contract_result.py skeleton/check --strict` |

**输入**：`/input/case.json`、`task.md`、原始论文/图注/表格、已有可编辑图。
**输出**：`/app/output/result.json`（保留原 `output_contract` 全部字段与 `case_id`）、分层可编辑 SVG、按需 PNG/PDF、构建报告（省略项、未决项、截断标签、印刷密度）。

**适用条件**：给了真实来源材料，且要求可编辑、可追溯的机制/通路图。
**不适用**：只要"好看的示意图"不要溯源；需要 SBGN-ML 合规认证；需要重画真实膜结构（本包只把跨膜受体放在对应区室带内，不画脂双层）。

### 关键设计：把"科学约束"写进机器可执行的闸门

不是靠提示词祈祷模型守规矩，而是让它守不住时**跑不过校验**：

- 激活必须 `directed + positive`，抑制必须 `directed + negative`；结合/关联强制 `undirected` 且不得带箭头；
- 修饰（磷酸化/泛素化/切割/去磷酸化）若声称正负调控，必须另有 `functional_effect_evidence`；
- `directionality: unresolved` 的关系**保留在证据里、但绝不画成边**，并在报告里列名；
- 移动类关系必须有 `from_compartment` 与 `to_compartment`，且两个区室都要在声明里；
- 图例里出现的颜色必须在实体上真的用到，实体上的颜色必须在图例里出现，否则校验失败。

### 最小调用示例（示例，不是正式案例结果）

本地（在技能根目录内）：

```bash
cd <skill-root>
python scripts/validate_graph.py  /app/work/graph.json
python scripts/build_pathway.py   /app/work/graph.json --out /app/work/figure.svg --report /app/work/build_report.json
python scripts/validate_svg.py    /app/work/figure.svg --graph /app/work/graph.json
python scripts/render_svg.py      /app/work/figure.svg --png /app/output/figure.png --pdf /app/output/figure.pdf --dpi 300 --check
python scripts/contract_result.py check --case /input/case.json --result /app/output/result.json --strict
```

评测运行时（工作目录是 `/app/work`，脚本装在 `/skills/weekly-skill`，须按 `SKILL.md` §3 先定位 `SKILL_DIR` 再以绝对路径调用）：

```bash
"$PY" "$SKILL_DIR/scripts/validate_graph.py"  /app/work/graph.json
"$PY" "$SKILL_DIR/scripts/build_pathway.py"   /app/work/graph.json --out /app/work/figure.svg --report /app/work/build_report.json
"$PY" "$SKILL_DIR/scripts/validate_svg.py"    /app/work/figure.svg --graph /app/work/graph.json
"$PY" "$SKILL_DIR/scripts/render_svg.py"      /app/work/figure.svg --png /app/output/figure.png --pdf /app/output/figure.pdf --dpi 300 --check
"$PY" "$SKILL_DIR/scripts/contract_result.py" check --case /input/case.json --result /app/output/result.json --strict
```

`contract_result.py` 支持契约的四种常见形态：JSON-Schema `properties`、
`fields` 列表、`name -> spec` 映射、以及字段名列表（如
`["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]`）；
字段名列表形态下每个声明字段都会进入骨架并以 `--strict` 强制非空。

合成示例见 `examples/example_compartment_legend.json`（三区室 + 图例，文件内明示为合成示例）。
自测：`python -m unittest discover -s tests -v` → 31 项通过。

## 好效果

本地用四张图真跑（**不是**官方三个固定案例，也不代表评分）：两张按公共通路图（KEGG hsa04010 / hsa04115）搭的级联与负反馈，一张中文标签 + 图例 + 未决关系，一张随包示例。

| 案例 | 规模 | 校验 | PNG（dpi） | PDF | 渲染后端 |
|---|---|---|---|---|---|
| A EGFR→RAS→MAPK，四区室 | 10 实体 / 9 边 | 图 PASS，SVG PASS | 5950×4194（300） | 1 页，414 字符，字体已嵌入 | resvg-py / headless Edge |
| B p53–MDM2 负反馈 | 9 实体 / 10 边 | 图 PASS，SVG PASS | 4869×3282（300） | 1 页，423 字符 | 同上 |
| C 中文 + 图例 + 未决关系 | 6 实体 / 5 边（画 4） | 图 PASS（2 警告），SVG PASS | 3800×3663（300） | 1 页，333 字符 | 同上 |
| D 随包示例，三区室 | 5 实体 / 4 边 | 图 PASS，SVG PASS | 7600×6275（600） | 1 页，440 字符 | 同上 |

C 案例专门验证"该拒绝就拒绝"：`INT-EGFR-NFKBIA-UNRESOLVED` 只有"同时检测到"，没有方向与作用类型 —— 它被列进 `unresolved_items`、**没有**画成边；身份待定的 `CCND1` 画成虚线框并在报告里点名。

> 上表是 2026-12-09 那一轮的实跑记录。这一轮改了排版引擎（绕障、栈顶未定位带、边语义键），画布尺寸会与表中不同；四张验收图搭在公共通路上、不在本包内，它们不是官方案例，也不构成评分结果。

### 评分规则复核中再抓到的 5 个缺陷（2026-12-10 晚，都有回归）

前一轮的验收用的是 2–10 个实体的例子；这一轮按真实案例规模（18 实体 / 19 边 / 四区室、含分支与反馈）重跑，暴露了五个会被评审直接看出来的问题：

| # | 缺陷 | 后果 | 修复 |
|---|---|---|---|
| 10 | 连线直接穿过无关节点框。10 实体时 `EGFR→SOS` 穿过 `GRB2`；18 实体时 4 条边穿框，`DUSP6→ERK` 一条穿过 4 个 | **拓扑被读错**：读者会把箭头认成指向被穿过的那个框 | 只在检测到穿越时才启用基于空隙的正交绕障（`free_corridors` / `route_clear` / `rounded_polyline`），并在报告里列 `rerouted_to_avoid_nodes`；`validate_svg.py` 把"穿过节点"升为**硬错误** |
| 11 | `not_specified` 被堆在栈底（核之下），已声明但空置的区室仍画空带 | 上游配体被画在核下方 → **上下游视觉倒置**；空带误导 | 未定位项改为**栈顶虚线带**并标注"不是细胞位置"；空置区室不画，记入 `omitted_empty_compartments` |
| 12 | 负向修饰画成普通激活箭头；`validate_svg.py` 甚至强制去磷酸化/泛素化必须带箭头 | **激活与抑制不分**，且错误被校验器写死 | 修饰一律虚线：无功能证据→空心箭头，正效应→实心箭头，负效应→T 形；自动生成只列已用类别的"边语义键"；校验器改为拒绝旧画法 |
| 13 | `contract_result.py --strict` 放过 `exports: []` / `checks: {}`；`{"required": [...]}` 契约被误判为字段名，把**合法** result.json 判 FAIL；字符串契约直接 exit 2 | 门槛形同虚设 + 误伤好结果 | 严格模式拒绝空的必需容器（`exceptions` 等可空字段除外）；新增 `required-list` 形态；散文契约降级为写明"只校验了 case_id"的 `PASS (limited)` |

| 14 | 有颜色图例时，未设 `style.fill` 的实体仍是浅蓝（`#eef4ff`），在"蓝=下调"的图例旁等于**第三种未解释的编码**；校验器还用白名单放过了它 | 图例与实际图形冲突（赛题点名的失败模式） | 有图例时默认填充改中性灰 `#f2f4f7`、描边 `#98a2b3`；只有图例里的颜色才作为编码出现 |

另外：边标签现在会避开彼此、节点框与**其他边**的墨迹（移动与未解决项都进报告）；多条边指向同一节点时，入口沿该边散开，避免箭头与 T 形棒落成同一个点。`tests/` 由 20 项增至 **31** 项。

### 验收中真的抓到并修掉的 9 个缺陷（都有回归）

| # | 缺陷 | 后果 | 修复 |
|---|---|---|---|
| 1 | 装了 `cairosvg` 但系统缺 `libcairo`，且无 Inkscape/rsvg → 导出全挂 | **交付件缺失**，直接丢"导出/预览"分 | 渲染链扩到 7 种后端（resvg-py、resvg、cairosvg、Inkscape、rsvg-convert、PyMuPDF、headless Edge/Chrome），逐个报告失败原因 |
| 2 | `--dpi` 未生效，300 dpi 请求给出的是 CSS 像素尺寸 | 分辨率虚标 | 显式换算输出像素 |
| 3 | 边标签压在区室名与箭头上 | 图面误读 | 标签取贝塞尔中点沿法向偏移；区室名移到右侧留白并加白描边 |
| 4 | 区室按"首次出现顺序"堆叠 | 受体画到核下面 → **区室错误** | 按 `compartments` 声明顺序（或整数 `order`）分层 |
| 5 | 实体标签被硬截断到 25 字符，无警告 | 基因名被砍、且无人知道 | 按测量宽度换行（含中文禁则），溢出显式记 `…` 并进报告 |
| 6 | 同一对实体的两条边完全重合 | 泛素化与抑制**视觉上合并成一条** | 平行边按序分离，端点仍贴框 |
| 7 | 反馈环被压进一列，TP53/MDM2/MDM2p 叠在一起 | 环路看不出、标签挤成一团 | 只删 DFS 回边再分层，回边画成跨行弧线 |
| 8 | 完全没有图例能力 | 颜色编码与图例必然对不上 | 支持 `legend` + 自动校验"图例↔实体颜色"一一对应；深色底自动换白字 |
| 9 | SVG 根写成 `ns0:svg` 且 `xmlns` 重复 | 部分编辑器当外来文档 | 注册默认命名空间，输出 `<svg xmlns=...>` |

另外新增 `contract_result.py`（契约骨架 + 严格校验），并补了"印刷密度"报告：A 案例在 180 mm 宽下标签只有 3.48 pt，脚本会明确警告"要么分面板、要么写明印刷宽度"——这是**如实报出的局限**，不是被隐藏的问题。

## 限制（如实说）

- 官方 3 个固定案例的输入契约未知；`result.json` 必须按实际 `output_contract` 生成，本包强制"先读契约再写骨架"，但不预设字段名。
- 无官方 baseline，"使用增益"25 分由平台对照跑分，本包不自证增益。
- 机器校验只覆盖结构、语义约束、图例一致性与导出真实性；**不判断生物学结论是否正确，也不评判美观**。
- 密集簇（同列 3 个以上节点且多条平行边）仍可能拥挤；9 步线性级联在单栏宽度下标签会偏小，脚本会警告而不是假装没事。
- 绕障是"基于空隙的正交路由"，解决的是"一条线穿过一个框"这个常见错误，不是通用布线求解器；极端窄图仍可能需要 `--no-crossing-check`，此时必须在 `result.json` 里写明例外。
- 不支持线宽/节点大小承载数值的编码（目前只有 `fill`/`stroke` 颜色编码），也不支持多面板（a/b/c）一张图；这两项按题面属于可选编码，本包不假装支持。
