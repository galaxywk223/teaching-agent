# 教学辅助 Agent

上传教材，用一句话提需求，就能得到讲义、教案、知识点清单或试卷。内容依据教材生成，每处都标出来源，可以导出 Word。

![界面截图](docs/screenshot.jpg)

## 安装：把这段话发给你的智能体

> 请帮我在本机安装并启动这个项目：https://github.com/galaxywk223/teaching-agent 。按 README 里「给智能体的安装步骤」操作，需要密钥时告诉我去哪里填，不要让我把密钥发在聊天里。

你自己只需要准备一个大模型密钥。推荐[阿里云百炼](https://bailian.console.aliyun.com/)，大模型和嵌入模型用同一个密钥；其他 OpenAI 兼容接口也可以。模型调用费用由各自的账号承担。

## 给智能体的安装步骤

不需要 Docker、Node.js 或数据库服务。

1. **检查 uv**：运行 `uv --version`。没有时按[官方说明](https://docs.astral.sh/uv/getting-started/installation/)安装，安装前先征得用户同意。Python 由 uv 自动准备，支持 3.11 至 3.13。
2. **下载并安装依赖**：

   ```
   git clone https://github.com/galaxywk223/teaching-agent.git
   cd teaching-agent
   uv sync
   ```

   国内网络较慢时，可设置环境变量 `UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple` 后重试。这会改动 `uv.lock`，不要提交。
3. **配置密钥**：把 `.env.example` 复制为 `.env`，请用户自己打开文件填写 `LLM_API_KEY`。不要让用户在聊天中发送密钥，也不要输出 `.env` 的内容。使用其他平台时，同时修改 `LLM_BASE_URL` 和 `LLM_MODEL`；该平台没有嵌入模型时，把 `EMBED_MODEL` 留空。
4. **自检**：运行 `uv run python -m app.check`。五项全部通过再继续，失败时按提示修正。自检会调用几次模型，费用极少。
5. **启动**：运行 `uv run python -m app.main`，浏览器会打开 <http://127.0.0.1:8765>。Windows 用户以后双击 `start.cmd` 即可。这个命令会一直运行，请在后台或单独的终端里启动。
6. **验收**：在网页上点「载入示例教材」，发送「瀑布模型有什么缺点？」。回答里出现黄色编号、点开能看到教材原文，就说明安装成功。

## 可选：识别扫描版 PDF

需要用扫描版教材，或者 PDF 里的公式、表格读出来是乱码时，再安装 [MinerU](https://github.com/opendatalab/MinerU)：

```
uv run python -m app.ocr
```

- 约占 1 GB 空间，装在项目的 `.mineru/` 目录里，删掉该目录即可卸载。
- 在本机识别，教材不会上传，也不需要密钥。没有独立显卡也能用。
- 装好后不用重启。上传时会自动识别扫描页；公式、表格乱码时，在核对章节的窗口点「用 MinerU 重读」。

参考速度：一台 RTX 4050 笔记本重读 40 页约 30 秒；同一台电脑只用 CPU，识别 8 页约 20 秒，均含加载模型的时间。

## 使用

1. 点页面顶部的教材名，上传教材，支持 PDF、Word（.docx）、Markdown 和 TXT。程序会列出识别到的章节，核对后点「入库」；分错的可以改名、合并或跳过。
2. 需要限定范围时，在同一处勾选章节；不勾选则由需求决定。
3. 输入需求，例如「按第三章出一份测验，10 道单选、5 道判断」。可以接着追问，如「再出一份不重复的」。
4. 点黄色编号核对教材原文，然后导出 Word。六类成果各有一只文件夹，点标签切换；演示时可以点「只看成果」放大。试卷可以分别导出学生卷和含答案的版本。

模型可能出错，正式使用前请核对内容。教材和成果保存在本机的 `data/` 目录；生成时，相关的教材片段会发送给你配置的模型平台。请只上传有权使用的资料。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 提示没有配置大模型 | 填写 `.env` 后重新启动 |
| MinerU 安装时下载失败 | 检查网络后重新运行安装命令，会接着下载。连不上 Hugging Face 时会自动改用 ModelScope |
| 提示密钥被拒绝或找不到模型 | 检查密钥、接口地址和模型名，确认平台已开通该模型 |
| 提示连不上向量库 | 确认没有同时打开两个本程序 |
| 端口被占用 | 在 `.env` 里修改 `PORT` |
| 想用 Attu 查看向量数据 | 启动 Docker 版 Milvus，在 `.env` 里填 `MILVUS_URI=http://127.0.0.1:19530`，已有教材会自动重建索引 |

## 工作原理

```mermaid
flowchart LR
    A[教材] --> P[读取文字<br>扫描页用 MinerU] --> Q[老师核对章节] --> B[切片] --> C[(Milvus 向量)]
    B --> D[(SQLite 业务数据)]
    E[一句话需求] --> F[判断意图] --> G[选择 Skill]
    G --> H[通过 MCP 检索教材] --> I[大模型生成] --> J[核对出处] --> K[网页预览与 Word]
    C --> H
    D --> H
```

| 位置 | 内容 |
| --- | --- |
| `app/ingest.py` | 读取文件、识别章节（编号、书签、字号）、切片 |
| `app/drafts.py` | 上传后的后台读取与章节核对 |
| `app/ocr.py` | 调用本地 MinerU 识别扫描页，可选 |
| `app/vectors.py` | 向量入库与检索，默认 Milvus Lite |
| `app/mcp_server.py` | 4 个 MCP 工具：列教材、列章节、检索原文、读取整章 |
| `app/agent.py` | 主流程：选技能、检索、生成、校验、标注出处 |
| `app/export.py` | Markdown 转 Word |
| `app/db.py` | 8 张业务表及其关系 |
| `skills/` | 6 个技能，每个是一份 `SKILL.md`；照样新建一个目录就能增加技能 |
| `web/` | 网页界面，原生 HTML、CSS 和 JavaScript |
| `eval/run_eval.py` | 检索命中率评测 |

程序运行时，其他支持 MCP 的智能体可以连接 `http://127.0.0.1:8765/mcp/` 查询教材。

数据表关系：

```mermaid
erDiagram
    books ||--o{ chapters : 包含
    chapters ||--o{ chunks : 切分为
    books |o--o{ runs : 用于
    runs ||--o{ steps : 记录
    runs ||--o| documents : 生成
    documents ||--o{ questions : 含有
    documents ||--o{ citations : 引用
    chunks |o--o{ citations : 来自
```

## 开发

```
uv run pytest                   # 自动测试，不联网
uv run python eval/run_eval.py  # 检索评测，会调用嵌入模型
```

在示例教材的 15 个改写问题上，前 3 段命中率为：`text-embedding-v4` 13/15，本地字面匹配 10/15（2026-12-25）。

代码采用 [MIT 许可证](LICENSE)。`web/vendor/` 内的 marked（MIT）、DOMPurify（Apache-2.0 / MPL-2.0）和思源黑体 Noto Sans SC（SIL OFL 1.1）遵循各自的许可证。扫描识别使用 MinerU，由用户另行安装，遵循 [MinerU 开源许可协议](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)。示例教材为自编，可自由使用。
