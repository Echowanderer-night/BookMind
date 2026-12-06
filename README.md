# 知阅 BookMind

选一本喜欢的书，找到下一本。知阅用其他读者的共同偏好、书籍题材和作者信息为新读者推荐图书，随喜欢的书目数量调整排序参数。

- **读者网站** 支持中英文检索、图书详情、个性化书单、评分反馈、撤销、访客书架、注册登录和同一服务内的跨浏览器同步。
- **实验网站** 并排比较三种排序结果，查看共同读者、各项得分、参数和排名快照。实验中心提供离线指标、训练曲线与逐人命中复核。

## 本机运行

使用 Python 3.11。仓库已包含两套网站的构建文件、Goodbooks-10k 四张数据表、训练产物和离线结果。无需 GPU、重新训练或配置外部服务。

~~~bash
git clone https://github.com/Echowanderer-night/BookMind.git
cd BookMind
python -m venv .venv
~~~

Windows PowerShell 运行 ` .\\.venv\\Scripts\\Activate.ps1 `，macOS 或 Linux 运行 `source .venv/bin/activate`，再执行以下命令。

~~~bash
python -m pip install -r requirements.txt
python launch.py
~~~

打开 [读者网站](http://127.0.0.1:8618/)。在另一个终端激活同一环境后执行 `python launch.py --showcase`，打开 [实验网站](http://127.0.0.1:8619/)。两端共用算法，各自使用独立的会话与数据库。服务仅监听本机，按 Ctrl+C 停止。加 `--no-browser` 可关闭自动打开网页。

首次启动会从 `artifacts/co.npy.gz` 解压共现矩阵并验证 SHA-256，需要约 200 MB 额外空间。已有矩阵会保留。账户和书架保存在 runtime 目录，默认不提交。BM_PORT、BM_DB 可分别覆盖端口与数据库位置。

书目简介与排序在本机可用。第三方图书封面按需从来源地址加载，离线或失效时显示书名插画。在具备相应使用权限的情况下，可安装 httpx 和 Pillow，运行 `python tools/cache_covers.py` 建立本地缓存，随后重启服务。

## 试一次推荐

在实验网站的空书架上选择《三体》，打开《火星救援》可查看 108 名共同读者及两路得分。在“推荐对比”中再加入《沙丘》和《火星救援》，精准推荐的首位变为《安德的游戏》。协同占比仍为 90%，共现收缩参数从 50 降至 10。

## 独立测试结果

主测试共 5,301 位读者，各档使用三个随机种子。NDCG@10 衡量隐藏高分书在前十名中的位置，覆盖率衡量前十书单合计涉及的不同书目占比。所有指标均为离线结果。

| 策略 | 三档平均 NDCG@10 | 书目覆盖率 |
| --- | ---: | ---: |
| 原自适应混合 | 0.44032 | 52.52% |
| 按偏好数量联合调参 | 0.49183 | 39.31% |

平均排序得分相对提高 11.70%，覆盖率有所下降。读者可以选择“换个口味”，切换为覆盖率 54.89% 的无收缩协同。详见[实验记录](docs/实验记录.md)。

## 目录与开发

| 目录 | 内容 |
| --- | --- |
| engine.py、api | 在线与离线共用的打分函数、FastAPI 服务、SQLite 账户与书架 |
| web | Vue 3、TypeScript、ECharts、矢量插画和两套构建产物 |
| data、offline | 数据、特征处理、模型对照、调参与复测 |
| artifacts | 参数、矩阵、模型权重、书目、封面来源及逐人排名 |
| tests、tools | 单元及集成测试、浏览器检查、书库处理与压测 |

修改前端时，在 web 目录使用 Node.js 24 和 pnpm 11，执行 `pnpm install --frozen-lockfile` 和 `pnpm run build`。开发服务器通过 `pnpm dev` 启动。

~~~bash
python -m pip install pytest httpx
python -m pytest -q tests
~~~

浏览器测试需要安装 Playwright 和 Edge。在读者版运行时执行 `python tools/reader_check.py` 和 `python tools/reader_journey.py`，在实验版运行时执行 `python tools/review.py`。账户测试 `python tools/account_check.py` 会创建临时账号，请在单独的数据库上运行读者服务并设置 BM_READER 指向该服务（默认端口 8623）。压测脚本 tools/benchmark.py 会写入实验版快照并更新性能记录。

## 独立训练环境

建议在副本上复现实验。关闭正在读取该副本的推荐服务，避免 Windows 锁定内存映射文件。训练会覆盖 artifacts 中的同名文件。原始数据已放入 data，无需下载。示例在独立的 Python 3.10 环境中执行，先安装适合硬件的 PyTorch 2.10.0。本机使用 CUDA 12.8 构建与 RTX 4060 Laptop 8 GB。CPU 也可运行，训练耗时会增加。

~~~powershell
python -m pip install torch==2.10.0 --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r offline/requirements.txt
python -m pip install recbole==1.2.1 --no-deps
python -m offline.prepare
python -m offline.cold
python -m offline.optimize
python -m offline.selection
python -m offline.audit
python -m offline.warm
~~~

训练依赖分开安装。仅使用 RecBole 模型类，使用项目自己的批采样、早停与统一评测程序，不依赖该框架的 Ray 调参、Plotly 和完整 Trainer。LightGCN 仅替换了不兼容新版 SciPy 的邻接矩阵构造。GPU 非确定性和不同硬件的浮点运算可能带来轻微差异。offline.prepare 会校验共现矩阵对角线；offline.cold 生成基础对照，offline.optimize 分别在主划分和复测划分上搜索参数，offline.selection 完成验证选型、主测试及换组复测。offline.warm 输出已有读者实验。offline.audit 从冷启动排名重算命中指标并同步网页复核数据。

## 不训练模型也可以复核

在项目根目录使用已安装 NumPy 的 Python 3.11 执行 `python -m offline.audit`。脚本从矩阵和保存的前十排名重新构造测试目标，检查用户隔离、重复推荐、偏好池泄漏、排序得分、召回率和覆盖率。任一检查失败都会停止。详见 [实验记录](docs/实验记录.md)。

 500 人预实验可单独运行 `python offline/pilot/pilot.py data`，对应 [原始输出](offline/pilot/metrics.jsonl)。预实验用于提出问题，正式实验统一了训练拆分和偏好池屏蔽规则，二者的绝对分数不直接比较。

## 数据与许可

原始数据来自 Zygmunt Zając 的 [Goodbooks-10k](https://github.com/zygmuntz/goodbooks-10k)，书目扩展来自 [Goodbooks-10k-extended](https://github.com/malcolmosh/goodbooks-10k-extended)。原始数据及相应数据改编部分按 CC BY-SA 4.0 共享，来源、变更和封面权利说明见 [data/LICENSE.txt](data/LICENSE.txt)。第三方组件及 RecBole 许可见 [docs/licenses](docs/licenses)。
