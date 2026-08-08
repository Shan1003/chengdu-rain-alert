# 成都下雨自动提醒(云端版)

每天 12:00 自动查询成都天气预报 → DeepSeek 判断是否下雨 → **下雨才**推送到你的微信,不下雨则安静跳过,不打扰。

**零成本、免服务器**:代码放在 GitHub 仓库,由 GitHub Actions 定时任务免费运行,不需要电脑开机,不需要自己买服务器。

## 工作原理

```
GitHub Actions 定时任务(每天 12:00 北京时间)
        ↓
main.py 调用和风天气 API 获取今日预报(免费)
        ↓
调用 DeepSeek API 判断今天是否下雨,并生成提醒消息
        ↓
下雨? ──是──→ PushPlus 推送到微信(关注公众号即可收到)
        │
        └──否──→ 打印"不下雨",结束(不推送)
```

## 部署步骤(只需做一次,约 10 分钟)

### 第 0 步:注册推送渠道(已完成 ✅)

程序通过 **PushPlus** 把消息推到你的微信,你的 token 已准备好:
`d1f644d10ec34129824832ce420b14d9`
(如还没关注"pushplus 推送助手"公众号,请先关注,否则收不到消息)

### 第 1 步:创建 GitHub 仓库(3 分钟)

1. 登录 https://github.com
2. 点右上角 **+** → **New repository**
3. Repository name 填:`chengdu-rain-alert`
4. 选 **Private**(私有,推荐,密钥更安全)
5. **不要**勾选 "Add a README file" 等任何初始化选项
6. 点 **Create repository**

### 第 2 步:上传代码文件(5 分钟,纯网页操作,不需要装 git)

1. 在刚创建的仓库页面,点 **Add file** → **Upload files**
2. 把以下 4 个文件拖进去(在项目文件夹里找):
   - `main.py`
   - `requirements.txt`
   - `README.md`
   - `.github/workflows/daily.yml`(注意保持 `.github/workflows/` 目录结构,在 GitHub 上传界面里可以先把鼠标悬停在文件夹上创建目录,或直接按路径层级添加)
3. 页面底部 Commit changes 输入说明(如 "init"),点 **Commit changes**

### 第 3 步:配置密钥 Secrets(3 分钟)

代码里的 API Key 不写在文件里,而是存到 GitHub 的加密 Secrets:

1. 仓库页面点 **Settings**(设置)
2. 左侧菜单点 **Secrets and variables** → **Actions**
3. 点 **New repository secret**,逐个添加(名称和值严格照抄):

| Secret 名称 | 值 |
|---|---|
| `QWEATHER_KEY` | `998dc735e76b48eca3f5e6c900fb97c4` |
| `QWEATHER_HOST` | `nx33jrjumt.re.qweatherapi.com` |
| `DEEPSEEK_API_KEY` | `sk-7a4d631fabb245c9ae7e46d4f630eaa5` |
| `PUSH_CHANNEL` | `pushplus` |
| `PUSHPLUS_TOKEN` | `d1f644d10ec34129824832ce420b14d9` |

> 想改城市?再加一个 Secret `CITY_CODE`(如北京 `101010100`)和 `CITY_NAME`(如 `北京`)即可。

### 第 4 步:手动测试一次(2 分钟)

1. 仓库页面点 **Actions** 标签
2. 左侧点 **成都下雨提醒**
3. 右侧点 **Run workflow** → 绿色按钮 **Run workflow**
4. 等 1-2 分钟,点进运行记录看日志;如果今天下雨,你的微信会收到一条提醒
5. 以后每天 12:00(北京时间)它都会自动运行,**不用再做任何操作**

## 常用操作

| 想做什么 | 怎么做 |
|---|---|
| 手动跑一次 | Actions 页 → 成都下雨提醒 → Run workflow |
| 查看运行日志 | Actions 页 → 点最新一次运行记录 → 展开步骤 |
| 修改城市 | Settings → Secrets → 改/加 CITY_CODE、CITY_NAME |
| 删除项目 | 仓库页面 Settings → 页面最底部 Danger Zone → Delete this repository |

## 费用说明

| 服务 | 费用 |
|---|---|
| GitHub(含 Actions 定时任务) | 免费,每月 2000 分钟,本项目每天跑 1 次约 1 分钟,绰绰有余 |
| 和风天气(个人开发版) | 免费,每日 1000 次调用,本项目每天 2 次 |
| DeepSeek API | 按量付费,每次判断约消耗几百 token,几分钱 |
| PushPlus | 免费版每天 200 条推送,本项目最多 1 条 |
