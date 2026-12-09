# AI 创收情报自动化抓取与清洗工作流 (MVP)

摆脱算法信息茧房与营销水文，建立 **“一手信源抓取 (RSS/RSSHub) -> 规则+SQLite去重 -> LLM 商业化清洗 -> 每日高价值简报推送”** 的自动化闭环。

## 快速开始

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 配置环境变量
复制 `.env.example` 为 `.env` 并填入你的大模型 API Key（默认兼容 DeepSeek / OpenAI / 硅基流动 / Gemini / Ollama）：
```bash
cp .env.example .env
```

### 3. 测试抓取（不消耗 LLM Token）
```bash
python main.py --dry-run
```

### 4. 完整运行（清洗 + 生成简报 + Webhook 推送）
```bash
python main.py
```
生成的简报会保存在 `output/digest_YYYY-MM-DD_HHMM.md`，同时支持推送到飞书、钉钉、Telegram 或 Bark。

## 自动化定时运行
项目已内置 `.github/workflows/daily_digest.yml`：
1. 将代码推送到你的 GitHub **私有仓库**。
2. 在仓库 `Settings -> Secrets and variables -> Actions` 中配置 `LLM_API_KEY` 和推送 Webhook。
3. 每天北京时间 08:30 自动抓取、清洗并推送到你的手机/聊天软件，零服务器成本。
