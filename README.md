# 枝序 · 教学编译器的模式穷尽性与冗余分支诊断

一题，专家级功能实现。输入是已类型化的有限模式树。目标是在不展开大规模值域的条件下定位不可达分支，给出最早遮蔽来源，并找出声明次序下的最小遗漏值。只向试做者提供 `task.md` 与 `starter/`，其他文件供评测与复查。

## 首次复现

在全新目录解压，或下载固定提交后进入含此文件的根目录。使用 Linux 和默认递归上限 1,000 的 CPython 3.12，评测入口仅依赖 Python 标准库，需要本地临时目录和可写的输出目录，无须联网或安装第三方包。实测 Linux 6.18.64 x86_64、CPython 3.12.16、glibc 2.41。下方校验和比对另用系统的 sha256sum 和 cmp。全套验证将新结果写入当前工作目录的 `replay/`，保留随包证据。

```sh
sha256sum -c SHA256SUMS
python3 verify.py --all
cmp report.json replay/report.json
cmp witnesses.json replay/witnesses.json
```

本次实测全套退出 0。旧程序通过旧测试 4/4，但只通过外部判定的 58/197，首个差异 G01。参考解与独立试做分别通过 197/197、取得 100/100。在临时副本上注入的六种语义变异、一个递归退化和三个运行前阻断对照全部被识别。故障目标的 exit 1 是被测对象的判定结果，最末一行才是全套验收结果。仅读取明细可用 `python3 -m json.tool report.json` 展开结构。

## 定点回放

```sh
python3 verify.py --target reference --case G01 --out inspect-gap
python3 verify.py --target trial --case O02 --out inspect-source
python3 verify.py --target guard --case U01 --out inspect-failure
```

前两项分别演示唯一缺口 (False,False) 与多个实际首个遮蔽来源。最后一项故意把可能失败的首行当作必成功，错误地把第 7 行归给第 2 行，单独运行应返回 1。`report.json` 按目标记录执行命令、样本 ID、期望值、实得值、首个差异路径及退出码。`probe_exit` 是工作进程的退出码，`case_exit` 是该样本判定码。`witnesses.json` 以相同 ID 关联类型、行号、守卫、模式、逐分支状态、遮蔽来源和遗漏见证。运行前拦截的目标没有伪造的样本输出。

|ID|数量|用途|
|---|---:|---|
|G01–06、R01–04、U01–06、O01–05|21|遗漏与排序、可达性、守卫、实际来源|
|E01–09|9|成员演化、回切、零元构造器、跨类型同名及深嵌套|
|S01–03|3|四层单例的 1,111 个节点，末位布尔缺口及联合遮蔽来源|
|D000–159|160|固定种子 48371 的复合模式和交叠分支|
|W01–04|4|48 布尔位、末位分割、组合来源及 64 个分支|

S01–03 计入 type 组。参考解以显式栈遍历列，不修改解释器限制。可用 `python3 verify.py --target reference --case S02` 查看尾列缺口，或用 `python3 verify.py --target trial --case S03` 查看联合来源。反向检查 `python3 verify.py --target stack --case S01` 在临时副本中恢复按列递归的故障，实测返回 1 并记录 RecursionError。三个样例均可按 ID 单独复验。

小域判定器独立枚举值并记录最早消费行。四个宽域样本只观察最多 6 个布尔坐标。任意被所有模式忽略的坐标可置 False 而不改变任何分支的匹配结果，且该代表是等价类中的最小值。因此逐类穷举既能判定消费来源，也能找出全域最小见证。未枚举 2 的 48 次方个值。每项在同一进程调用两次，检查稳定性、输入未变、结构合法。有限域和宽域分组运行，每次子进程限制 10 秒。额外的 `python3 -B tests/extra.py` 用种子 14、937、30011 各产生 160 项，每个实现另测 480 项，未计入主评分。额外样例 ID 使用 `X种子-D编号`，编号为 000 至 159。可运行 `python3 verify.py --target trial --case X937-D071` 单独复验。

## 还原答卷与复用

以下可选操作使用 GNU patch（实测 2.8）。在全新根目录执行，`trial` 可换为 `solution`。另交答卷时同样提供完整起始目录，不要把参考文件送入答题上下文。

```sh
cp -R starter work-trial
patch -d work-trial -p1 < trial/answer.patch
cmp work-trial/analysis.py trial/analysis.py
cmp work-trial/test_candidate.py trial/test_candidate.py
(cd work-trial && python3 -B -m unittest -v test_legacy test_candidate && python3 -B example.py)
python3 verify.py --candidate work-trial --out inspect-work
```

只执行已审阅、可信的代码。默认子进程并非安全沙箱。外部新答卷的自动分数不包含尚未进行的源码审阅。完整评分和阻断条件见 `rubric.md`。未实际运行 Harbor 或容器，交付采用独立可运行的标准库目录布局。

## 文件导览

- `task.md`、`starter/` 为冻结的题面、类型定义、旧程序、回归测试、示例和种子。
- `solution/`、`trial/` 各含两个可替换文件、由最终源码与冻结起点生成的统一差异 `answer.patch` 及逐行依据 `review.md`。试做版本、独立性边界和自测记录见 `trial/review.md`。
- `verify.py` 调用 `tests/` 中的生成器、值级判定器、子进程探针、变异及源码检查。`tests/frozen.json` 固定语料与规则，`tests/reviews.json` 将审阅分绑定到答卷哈希。
- `evidence/commands.json` 列真实运行目录、指令、UTC 时间、子进程墙钟秒数、退出码和对应合并输出的原始日志。重跑的耗时可不同。根目录两个 JSON 是该次全套执行生成的未修改结果。
- `SOURCES.md` 说明材料来源和许可边界。`SHA256SUMS` 列出除清单自身之外的全部交付文件。
