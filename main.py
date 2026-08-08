# -*- coding: utf-8 -*-
"""
成都各区下雨自动提醒(云端版)
============================================
流程:
  1. 和风天气 API 获取成都各区域今日预报(免费)
  2. 规则判断各区今天是否下雨(天气现象含雨/雷/雪等)
  3. 有区域下雨才推送:汇总一条消息发到微信(PushPlus / Server酱)
  4. 全区不下雨则静默结束(不推送)

部署方式:GitHub 仓库 + GitHub Actions 定时任务(每天 05:00 / 11:00 北京时间自动运行),
无需本地电脑开机,无需服务器。

配置(环境变量,由 GitHub Secrets 提供):
  QWEATHER_KEY      和风天气 API Key(必填)
  QWEATHER_HOST     和风天气 API Host(必填,如 nx33jrjumt.re.qweatherapi.com)
  AREA_LIST         区域列表(可选,默认成都主城六区)
                    格式:区域名:区域代码,多个用英文逗号分隔
                    例:成华区:101270120,双流区:101270106
  DEEPSEEK_API_KEY  DeepSeek API Key(必填,用于生成提醒文案)
  DEEPSEEK_MODEL    DeepSeek 模型(默认 deepseek-v4-flash)
  PUSH_CHANNEL      推送渠道:pushplus(默认)或 serverchan
  PUSHPLUS_TOKEN    PushPlus token(pushplus 渠道必填)
  PUSHPLUS_TOPIC    PushPlus 一对多群组编码(可选,填了则群组内所有成员都能收到)
  SERVERCHAN_KEY    Server酱 SendKey(serverchan 渠道必填)
  TEST_PUSH         测试模式:填 true 时,即使全区不下雨也会强制推送一条测试消息(用于验证推送链路)

本地测试:
  set QWEATHER_KEY=xxx && set DEEPSEEK_API_KEY=xxx && python main.py
"""
import gzip
import json
import os
import re
import sys
import urllib.parse
import urllib.request

DEFAULT_AREA_LIST = "成华区:101270120,双流区:101270106,锦江区:101270116,武侯区:101270117,青羊区:101270118,金牛区:101270119"

RAIN_KEYWORDS = ("雨", "雷", "雪", "冰雹", "冻雨")


def env(name, required=False):
    val = os.environ.get(name, "").strip()
    if required and not val:
        print("[错误] 缺少环境变量: " + name)
        sys.exit(1)
    return val


def parse_areas(text):
    """解析区域列表:'成华区:101270120,双流区:101270106' -> [('成华区','101270120'), ...]"""
    areas = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            name, code = item.rsplit(":", 1)
            areas.append((name.strip(), code.strip()))
        else:
            areas.append((item, item))
    if not areas:
        print("[错误] 区域列表为空")
        sys.exit(1)
    return areas


def http_get_json(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (rain-alert)",
        "Accept-Encoding": "gzip",
    })
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = resp.read()
    if data[:2] == b"\x1f\x8b":          # gzip 解压
        data = gzip.decompress(data)
    return json.loads(data.decode("utf-8"))


def fetch_3d(area_code):
    """3天预报:今天白天/夜间天气现象、温度、湿度,失败返回 None"""
    key = env("QWEATHER_KEY", required=True)
    host = env("QWEATHER_HOST", required=True)
    body = http_get_json(
        "https://{}/v7/weather/3d?location={}&key={}".format(host, area_code, key))
    if body.get("code") != "200":
        print("[错误] 3d 接口返回: " + json.dumps(body, ensure_ascii=False)[:200])
        return None
    today = body["daily"][0]
    return {
        "date": today["fxDate"],
        "text_day": today["textDay"],      # 白天天气现象,如"阵雨"
        "text_night": today["textNight"],  # 夜间天气现象
        "temp_min": today["tempMin"],
        "temp_max": today["tempMax"],
        "humidity": today.get("humidity", "-"),   # 相对湿度%
    }


def fetch_now(area_code):
    """实时天气:当前体感温度,失败返回 None"""
    key = env("QWEATHER_KEY", required=True)
    host = env("QWEATHER_HOST", required=True)
    body = http_get_json(
        "https://{}/v7/weather/now?location={}&key={}".format(host, area_code, key))
    if body.get("code") != "200":
        return None
    now = body.get("now", {})
    return {"feels_like": now.get("feelsLike", "-"), "text_now": now.get("text", "")}


def should_alert(info):
    """规则判断该区域今天是否可能下雨(只看天气现象,准确可靠)"""
    text = info["text_day"] + info["text_night"]
    if any(k in text for k in RAIN_KEYWORDS):
        return True
    # 保守补充:湿度极高(>=95%)且阴/多云,可能随时下雨
    if info["humidity"] not in ("-", ""):
        try:
            if float(info["humidity"]) >= 95 and ("阴" in text or "多云" in text):
                return True
        except Exception:
            pass
    return False


def gen_message(area_name, info):
    """DeepSeek 生成提醒文案(仅下雨的区域调用)"""
    key = env("DEEPSEEK_API_KEY", required=True)
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")
    from openai import OpenAI
    client = OpenAI(api_key=key, base_url="https://api.deepseek.com")
    system = (
        "你是天气播报助手。根据提供的某区域天气预报,给出一条简短自然的提醒消息。\n"
        "要求:30-60字,包含天气现象、气温和实用建议(如带伞/防雨防滑/补水等),语气亲切口语化。\n"
        "直接输出提醒内容本身,不要输出任何其他文字,不要加引号和前缀。"
    )
    user = (
        "区域:{}\n日期:{}\n白天天气:{},夜间天气:{}\n"
        "气温:{}℃ ~ {}℃\n相对湿度:{}%\n当前体感温度:{}℃\n"
        "请生成提醒消息。".format(
            area_name, info["date"], info["text_day"], info["text_night"],
            info["temp_min"], info["temp_max"], info["humidity"],
            info["feels_like"]))
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.7,
    )
    return resp.choices[0].message.content.strip()


def push_wechat(title, content):
    """推送到微信(PushPlus 或 Server酱,二选一)"""
    channel = os.environ.get("PUSH_CHANNEL", "pushplus").strip().lower()
    if channel == "serverchan":
        sendkey = env("SERVERCHAN_KEY", required=True)
        url = "https://sctapi.ftqq.com/{}.send?title={}&desp={}".format(
            sendkey, urllib.parse.quote(title), urllib.parse.quote(content))
        with urllib.request.urlopen(url, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        print("Server酱 推送结果: " + json.dumps(result, ensure_ascii=False))
        if result.get("code") != 0:
            sys.exit(1)
    else:  # pushplus(默认)
        token = env("PUSHPLUS_TOKEN", required=True)
        body = {"token": token, "title": title, "content": content}
        topic = env("PUSHPLUS_TOPIC")   # 一对多群组编码,可选
        if topic:
            body["topic"] = topic
        req = urllib.request.Request(
            "https://www.pushplus.plus/send",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        print("PushPlus 推送结果: " + json.dumps(result, ensure_ascii=False))
        if result.get("code") != 200:
            sys.exit(1)


def build_summary(rain_areas, date):
    """生成汇总推送内容(上下午分段 + 湿度 + 体感)"""
    lines = ["【成都 · {}】".format(date), "今天以下区域可能下雨:", ""]
    for a in rain_areas:
        lines.append(
            "🌧 {} 白天{}/夜间{} {}~{}℃ 湿度{}% 体感{}℃".format(
                a["name"], a["text_day"], a["text_night"],
                a["temp_min"], a["temp_max"], a["humidity"], a["feels_like"]))
    lines.append("")
    lines.extend(a["message"] for a in rain_areas)
    return "\n".join(lines)


def build_test_summary(areas_info, date):
    """测试模式: 全区不下雨时强制发送的测试消息(验证推送链路)"""
    lines = [
        "【成都 · {}】系统测试".format(date),
        "今天各区预报无雨,本条为测试消息,收到即证明推送链路正常。",
        "",
    ]
    for a in areas_info:
        lines.append(
            "{}: 白天{}/夜间{} {}~{}℃ 湿度{}% 体感{}℃".format(
                a["name"], a["text_day"], a["text_night"],
                a["temp_min"], a["temp_max"], a["humidity"], a["feels_like"]))
    lines.append("")
    lines.append("(收到此消息 = 你的微信已接入成功,无需回复)")
    return "\n".join(lines)


def main():
    area_list = os.environ.get("AREA_LIST", "").strip()
    if not area_list:
        # 兼容旧的 CITY_LIST/CITY_NAME/CITY_CODE 配置,都没有则默认成都六区
        legacy = os.environ.get("CITY_LIST", "").strip()
        if legacy:
            area_list = legacy
        else:
            name = os.environ.get("CITY_NAME", "")
            code = os.environ.get("CITY_CODE", "")
            area_list = "{}:{}".format(name, code) if (name and code) else DEFAULT_AREA_LIST
    areas = parse_areas(area_list)
    print("监控区域: " + ", ".join("{}[{}]".format(n, c) for n, c in areas))

    test_push = os.environ.get("TEST_PUSH", "").strip().lower() in ("1", "true", "yes", "on")
    if test_push:
        print(">>> 测试模式开启: 本次运行将强制发送测试消息")

    all_areas = []   # 所有区的完整信息(测试消息用)
    rain_areas = []  # 下雨的区(正常推送用)
    for area_name, area_code in areas:
        d3 = fetch_3d(area_code)
        if d3 is None:
            continue
        now = fetch_now(area_code) or {"feels_like": "-", "text_now": ""}
        info = dict(d3, feels_like=now["feels_like"], text_now=now["text_now"])
        print("天气({}): {}日 白天{} 夜间{} {}~{}℃ 湿度{}% 体感{}℃".format(
            area_name, info["date"], info["text_day"], info["text_night"],
            info["temp_min"], info["temp_max"], info["humidity"], info["feels_like"]))

        item = {
            "name": area_name, "date": d3["date"],
            "text_day": info["text_day"], "text_night": info["text_night"],
            "temp_min": info["temp_min"], "temp_max": info["temp_max"],
            "humidity": info["humidity"], "feels_like": info["feels_like"],
        }
        all_areas.append(item)

        if not should_alert(info):
            print("{} 今天不下雨".format(area_name))
            continue
        message = gen_message(area_name, info)
        print("{} 可能下雨,文案: {}".format(area_name, message))
        rain_areas.append(dict(item, message=message))

    if rain_areas:
        date = rain_areas[0]["date"]
        title = "成都今日下雨提醒({}个区)".format(len(rain_areas))
        content = build_summary(rain_areas, date)
        print("---- 推送内容预览 ----")
        print(content)
        print("----------------------")
        push_wechat(title, content)
        print("推送完成")
        return

    # 全区不下雨
    if test_push and all_areas:
        date = all_areas[0]["date"]
        content = build_test_summary(all_areas, date)
        print("---- 测试消息预览 ----")
        print(content)
        print("----------------------")
        push_wechat("成都下雨提醒 · 测试消息", content)
        print("测试模式: 已强制发送测试消息")
        return

    print("所有区域均不下雨,不推送,程序结束")


if __name__ == "__main__":
    main()
