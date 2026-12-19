<h1 align="center">军师爱丽丝</h1>

<p align="center"><strong>把一段单聊整理成可以翻回原话的报告。</strong><br>THZH Alice · Cordis 插件　/　Windows　/　Python 3.11+</p>

<p align="center">
  <a href="https://github.com/deliciouskfc/junshi-alice/releases/latest/download/junshi-alice.zip"><strong>下载插件</strong></a>　·　
  <a href="https://github.com/deliciouskfc/junshi-alice/releases/latest/download/junshi-alice-demo.html">下载完整示例报告</a>　·　
  <a href="#安装">安装说明</a>　·　
  <a href="cordis/she-love-me/README.md">使用手册</a>
</p>

> **20:18　我**　刚到。你呢？你家不是在反方向吗？<br>
> **20:19　小夏**　嗯。<br>
> **20:20　小夏**　想和你多走一会儿。

只看一个「嗯」，你可能会错过下一句。军师爱丽丝会整理两个人的聊天节奏，也让你回到某个具体的夜晚，看看那句话前后发生了什么。

## 使用成果

下面的截图来自插件运行时的工作台和离线报告。你可以用同一份 [34 条虚构聊天](examples/long-way.md) 复现统计，也可以直接下载上方的 HTML 报告，在浏览器里展开引用。

![军师爱丽丝报告首页，34 条消息、8 段对话和 3 项行为指标](docs/images/report.jpg)

这份样例从 6 月 3 日到 6 月 18 日，共有 8 天聊天。双方各主动开场 4 次。消息换人时，「我」的回复间隔中位数为 2 分钟，小夏为 1 分钟。统计只看消息发出时间，无法知道对方何时读到。

### 从一句解读，回到它引用的原话

点开「查看原话」，可以逐条核对时间、说话人和内容。示例中，爱丽丝把「嗯」和下一句放在了一起。

![AI 评分、可回查信号和展开的三条引用](docs/images/evidence.jpg)

这里的 **AI 解读采用固定示例**，便于任何人在离线环境复现。示例中的引用由插件核验，信号分数由程序计算。实际使用时可以选自己的 Agent。没有对应证据的维度留空，分数不能换算成喜欢你的概率。

### 搜索「多走一会儿」

「原文回查」会高亮命中的消息，连同相邻对话一起展示。你也可以先缩小日期范围，再搜索关键词。

![在原文回查中高亮多走一会儿以及前后消息](docs/images/lookup.jpg)

<details>
<summary><strong>展开查看工作台和导入入口</strong></summary>

![军师爱丽丝本机工作台，包含文件导入和连接本机微信入口](docs/images/workbench.jpg)

</details>

## 先试一次

下载并解压 [插件包](https://github.com/deliciouskfc/junshi-alice/releases/latest/download/junshi-alice.zip)，在解压目录打开 PowerShell。已安装 Python 3.11 或更高版本即可生成示例，无需登录微信、安装 Alice 或配置模型。

```powershell
python -I -B -X utf8 .\tools\demo.py
```

打开 `work\demo\junshi-alice-demo.html`，就能看到上面的完整报告。每次运行会在独立目录中生成样例，不会查询已有档案。

## 安装

**只想导入文件**，运行下列命令即可打开独立工作台。

```powershell
.\start.ps1
```

点「导入聊天」，选 `examples\long-way.md`，在「本人名称或 ID」填 `我`。确认导入后点「生成报告」。也支持 UTF-8 的 TXT、Markdown、微信单聊 JSON 和 QQ Chat Exporter 的 CleanMessage JSON。

**想在 THZH Alice 里使用**，需要 Windows 版 THZH Alice。插件按 22.1.0 的 AL-1S Cordis 核心适配。在解压目录运行以下命令。

```powershell
.\cordis\install.ps1
```

打开 Alice 的「插件中心」，点「重扫外部插件」，找到「军师爱丽丝」，点「打开分析工作台」。安装器会写入两个位置。

| 位置 | 用途 |
| --- | --- |
| `%LOCALAPPDATA%\THZH Alice\plugins\she-love-me` | 插件主体，保留兼容 ID |
| `%USERPROFILE%\.thzh-alice\plugins\she-love-me.mjs` | Cordis 发现入口 |

安装脚本遇到内容不同的已有文件会停止。升级前请先停用插件，备份并移走旧主体和发现入口，保留数据目录。自定义安装目录可传 `-AliceRoot` 和 `-DiscoveryRoot`。

### 可选功能

首次运行时，脚本会自动找到 PATH 中的 Python，并生成本地 `cordis\she-love-me\runtime.json`。如需自选路径或接入其他工具，可在首次启动或安装前运行 `configure.ps1`。已有配置可直接编辑。已安装的插件读取安装目录内的配置，编辑后请热重载。

| 想使用的功能 | 需要的配置 |
| --- | --- |
| 指定解释器和存储目录 | `-Python` 指向 python.exe，`-Storage` 指定本机文件夹 |
| 本机微信单聊 | 已配置好数据源的 WeFlow CLI 1.34 与 Node.js 24。用 `-WeFlow` 指定 CLI 的 JS 入口，必要时用 `-Node` 指定 node.exe |
| Codex 评分 | `-Codex` 指向可执行文件，`-Model` 填入 Alice 已配置的模型名，`-AlicePort` 默认 50100 |
| Gemini 评分 | `-Agy` 指向已登录并支持 Gemini 4 Neon XHigh 的 agy 可执行文件 |
| 在当前 Agent 里选人 | Codex 可加载 [alice-chat 技能](.agents/skills/alice-chat/SKILL.md)，用 `$alice-chat` 调用。支持技能斜杠命令的客户端可用 `/alice-chat` |
| 桌宠与用量面板 | 在 Windows x64 上运行 `.\cordis\pet\build.ps1`，启动 `build\小爱丽丝.exe`。构建需要 .NET Framework 的 C# 编译器 |

连接微信时，先搜索或选择一位联系人，再选「仅本机统计」或一个 Agent。提交后会显示当前阶段、进度和预计剩余时间。微信接口只覆盖本机数据源可以提供的记录。AI 解读没有通过校验时，可保留统计、单独重试评分。

## 数据与隐私

- 只处理你有权使用的聊天。文件导入、本机统计、原文搜索和 HTML 生成均可离线完成。插件不会代发微信消息。
- 选择 AI 后，所选 Agent 会收到统计和最多 640 条抽样文本，每条最多 210 个字符，可能由云端处理。程序会遮盖部分常见标识，样本仍可能包含个人信息。格式校验失败时，同一服务可能自动重试一次。
- 有 D 盘时默认使用 `D:\JunshiAlice`，其他电脑默认使用 `%LOCALAPPDATA%\JunshiAlice`。其中 `data` 存档，`work` 保存任务文件。正式报告可能包含原话，分享前请检查内容。
- 本仓库只附虚构对话和对应截图。请勿把自己的聊天、配置、任务文件或报告提交到仓库或 Issue。

## 开发与来源

```powershell
python -B -X utf8 -m unittest discover -s .\cordis\tests
node --check .\cordis\she-love-me\index.mjs
```

插件入口为 [index.mjs](cordis/she-love-me/index.mjs)，服务名为 `sheLoveMe`。详见[服务接口](cordis/she-love-me/README.md#服务接口)和[评分规则](cordis/she-love-me/references/report-schema.md)。

本项目基于 [863401402/she-love-me](https://github.com/863401402/she-love-me) 的统计、导入和证据校验代码开发，保留 [MIT 许可](LICENSE)。角色插画为非官方同人素材，详见[来源说明](NOTICE.md)。
