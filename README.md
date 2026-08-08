# 成都各区下雨自动提醒(云端版)

每天 **05:00 和 11:00** 自动查询**成都各区域**天气预报 → 判断是否下雨 → **有区域下雨才推送**一条汇总消息到微信(你和家人朋友都能收到),全区不下雨则安静跳过,不打扰。

**零成本、免服务器**:代码放在 GitHub 仓库,由 GitHub Actions 定时任务免费运行,不需要电脑开机,不需要自己买服务器。

## 工作原理

```
GitHub Actions 定时任务(每天 05:00 / 11:00 北京时间)
        ↓
main.py 调用和风天气 API 获取成都各区域今日预报(免费)
        ↓
规则判断各区是否下雨(天气现象含雨/雷/雪 → 下雨)
        ↓
有区域下雨? ──是──→ DeepSeek 生成提醒文案 → PushPlus 推送(支持一对多群组)
        │
        └──否──→ 打印"不下雨",结束(不推送)
```

推送内容(上下午分段 + 湿度 + 体感温度):

```
【成都 · 2026-08-09】
今天以下区域可能下雨:

🌧 龙泉驿区 白天阵雨/夜间晴 23~33℃ 湿度85% 体感25℃
🌧 郫都区 白天多云/夜间阵雨 21~33℃ 湿度77% 体感23℃

龙泉驿区白天有阵雨，出门记得带伞哦！
郫都区夜间有阵雨，晚上出门带把伞。
```

## 已配置的监控区域(成都主城六区)

| 区域 | 和风 LocationID |
|---|---|
| 成华区 | 101270120 |
| 双流区 | 101270106 |
| 锦江区 | 101270116 |
| 武侯区 | 101270117 |
| 青羊区 | 101270118 |
| 金牛区 | 101270119 |

想调整区域:改仓库里 `main.py` 顶部的 `DEFAULT_AREA_LIST`(格式 `区域名:LocationID,` 逗号分隔),或配置 `AREA_LIST` Secret。

## 部署步骤(只需做一次,约 10 分钟)

### 第 0 步:注册推送渠道(已完成 ✅)

程序通过 **PushPlus** 把消息推到微信(关注"pushplus 推送助手"公众号即可收到)。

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
   - `.github/workflows/daily.yml`(注意保持 `.github/workflows/` 目录结构)
3. 页面底部 Commit changes 输入说明(如 "init"),点 **Commit changes**

### 第 3 步:配置密钥 Secrets(3 分钟)

1. 仓库页面点 **Settings**(设置)
2. 左侧菜单点 **Secrets and variables** → **Actions**
3. 点 **New repository secret**,逐个添加:

| Secret 名称 | 值 | 必填 |
|---|---|---|
| `QWEATHER_KEY` | `998dc735e76b48eca3f5e6c900fb97c4` | ✅ |
| `QWEATHER_HOST` | `nx33jrjumt.re.qweatherapi.com` | ✅ |
| `DEEPSEEK_API_KEY` | `sk-7a4d631fabb245c9ae7e46d4f630eaa5` | ✅ |
| `PUSH_CHANNEL` | `pushplus` | ✅ |
| `PUSHPLUS_TOKEN` | `d1f644d10ec34129824832ce420b14d9` | ✅ |
| `PUSHPLUS_TOPIC` | 一对多群组编码(见下方"一对多推送") | 可选 |

### 第 4 步:手动测试一次(2 分钟)

1. 仓库页面点 **Actions** 标签
2. 左侧点 **成都下雨提醒**
3. 右侧点 **Run workflow** → 绿色按钮 **Run workflow**
4. 等 1-2 分钟,点进运行记录看日志;如果某区下雨,微信会收到一条汇总提醒
5. 以后每天 05:00 / 11:00(北京时间)自动运行,**不用再做任何操作**

## 一对多推送(让家人朋友也收到)

1. 电脑浏览器打开 https://www.pushplus.plus,微信扫码登录
2. **发送消息** → **一对多消息** → **新建群组**,记下**群组编码**
3. 点 **查看二维码**,把二维码发给家人,让他们微信扫码加入群组
4. 在 GitHub 仓库 **Settings → Secrets** 里新增一个 Secret:
   - 名称:`PUSHPLUS_TOPIC`
   - 值:你创建的**群组编码**
5. 之后推送的消息,群组内所有成员都能收到

## 常用操作

| 想做什么 | 怎么做 |
|---|---|
| 手动跑一次 | Actions 页 → 成都下雨提醒 → Run workflow |
| 查看运行日志 | Actions 页 → 点最新一次运行记录 → 展开步骤 |
| 调整区域 | 改 main.py 里 `DEFAULT_AREA_LIST`,或配 `AREA_LIST` Secret |
| 删除项目 | 仓库页面 Settings → 页面最底部 Danger Zone → Delete this repository |

## 费用说明

| 服务 | 费用 |
|---|---|
| GitHub(含 Actions 定时任务) | 免费,每月 2000 分钟,本项目每天跑 2 次约 2 分钟,绰绰有余 |
| 和风天气(个人开发版) | 免费,每日 1000 次调用,本项目每天约 24 次 |
| DeepSeek API | 按量付费,每次生成文案约消耗几百 token,几分钱 |
| PushPlus | 免费版每天 200 条推送,本项目最多 1 条 |

> 说明:和风天气免费版不提供官方"降水概率"字段(逐小时/分钟级降水为付费功能),程序用"天气现象 + 湿度"综合判断下雨,效果接近。
