# -*- coding: utf-8 -*-
"""
多城市下雨自动提醒(云端版)
============================================
流程:
  1. 和风天气 API 获取各城市今日预报(免费)
  2. DeepSeek 判断每个城市今天是否下雨,并生成提醒消息
  3. 下雨才推送:通过 Server酱 / PushPlus 发到微信
  4. 不下雨的城市静默跳过

部署方式:GitHub 仓库 + GitHub Actions 定时任务(每天 12:00 北京时间自动运行),
无需本地电脑开机,无需服务器。

配置(环境变量,由 GitHub Secrets 提供):
  QWEATHER_KEY      和风天气 API Key(必填)
  QWEATHER_HOST     和风天气 API Host(必填,如 nx33jrjumt.re.qweatherapi.com)
  CITY_LIST         城市列表(可选,默认成都+杭州+东莞+广州)
                    格式:城市名:城市代码,多个城市用英文逗号分隔
                    例:成都:101270101,杭州:101210101,东莞:101281601,广州:101280101
  DEEPSEEK_API_KEY  DeepSeek API Key(必填)
  DEEPSEEK_MODEL    DeepSeek 模型(默认 deepseek-v4-flash)
  PUSH_CHANNEL      推送渠道:pushplus(默认)或 serverchan
  PUSHPLUS_TOKEN    PushPlus token(pushplus 渠道必填)
  SERVERCHAN_KEY    Server酱 SendKey(serverchan 渠道必填)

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

DEFAULT_CITY_LIST = "成都:101270101,杭州:101210101,东莞:101281601,广州:101280101"


def env(name, required=False):
    val = os.environ.get(name, "").strip()
    if required and not val:
        print("[错误] 缺少环境变量: " + name)
        sys.exit(1)
    return val


def parse_cities(text):
    """解析城市列表:'成都:101270101,杭州:101210101' -> [('成都','101270101'), ...]"""
    cities = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            name, code = item.rsplit(":", 1)
            cities.append((name.strip(), code.strip()))
        else:
            cities.append((item, item))
    if not cities:
        print("[错误] 城市列表为空")
        sys.exit(1)
    return cities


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


def fetch_weather(city_code, city_name):
    """和风天气:取今天(3天预报第1天)的天气现象和温度,失败返回 None"""
    key = env("QWEATHER_KEY", required=True)
    host = env("QWEATHER_HOST", required=True)
    body = http_get_json(
        "https://{}/v7/weather/3d?location={}&key={}".format(host, city_code, key))
    if body.get("code") != "200":
        print("[错误] {} 和风天气接口返回: {}".format(
            city_name, json.dumps(body, ensure_ascii=False)))
        return None
    today = body["daily"][0]
    return {
        "city": city_name,
        "date": today["fxDate"],
        "text_day": today["textDay"],      # 白天天气现象,如"阵雨"
        "text_night": today["textNight"],  # 夜间天气现象
        "temp_min": today["tempMin"],
        "temp_max": today["tempMax"],
    }


def ask_deepseek(weather):
    """DeepSeek 判断是否下雨并生成提醒消息,返回 (is_raining, message)"""
    key = env("DEEPSEEK_API_KEY", required=True)
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")
    from openai import OpenAI
    client = OpenAI(api_key=key, base_url="https://api.deepseek.com")
    system = (
        "你是天气播报助手。根据用户提供的城市天气预报,判断今天该城市是否可能下雨。\n"
        "只输出一个 JSON 对象,不要输出任何其他文字,格式为:\n"
        '{"is_raining": true或false, "message": "..."}\n'
        "其中:is_raining 为是否下雨的判断;"
        "如果下雨,message 给出一条简短自然的提醒(30-80字,包含天气现象、温度、建议带伞等,语气亲切);"
        "如果不下雨,message 为空字符串。"
    )
    user = (
        f"城市:{weather['city']},日期:{weather['date']}\n"
        f"白天天气:{weather['text_day']},夜间天气:{weather['text_night']}\n"
        f"气温:{weather['temp_min']}℃ ~ {weather['temp_max']}℃\n"
        "请判断今天该城市是否下雨。"
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.3,
    )
    text = resp.choices[0].message.content
    try:
        m = re.search(r"\{.*\}", text, re.S)
        data = json.loads(m.group(0))
        is_raining = bool(data.get("is_raining"))
        message = str(data.get("message", "")).strip()
    except Exception:
        # 兜底:按关键词判断
        weather_text = weather["text_day"] + weather["text_night"]
        is_raining = any(k in weather_text for k in ("雨", "雷", "雪", "冰雹"))
        message = ""
    return is_raining, message


def push_wechat(title, content):
    """推送到微信(PushPlus 或 Server酱,二选一)"""
    channel = os.environ.get("PUSH_CHANNEL", "pushplus").strip().lower()
    if channel == "serverchan":
        sendkey = env("SERVERCHAN_KEY", required=True)
        url = "https://sctapi.ftqq.com/{}.send?title={}&desp={}".format(
            sendkey,
            urllib.parse.quote(title),
            urllib.parse.quote(content),
        )
        with urllib.request.urlopen(url, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        print("Server酱 推送结果: " + json.dumps(result, ensure_ascii=False))
        if result.get("code") != 0:
            sys.exit(1)
    else:                                    # pushplus(默认)
        token = env("PUSHPLUS_TOKEN", required=True)
        body = json.dumps({"token": token, "title": title, "content": content}).encode("utf-8")
        req = urllib.request.Request(
            "https://www.pushplus.plus/send", data=body,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        print("PushPlus 推送结果: " + json.dumps(result, ensure_ascii=False))
        if result.get("code") != 200:
            sys.exit(1)


def main():
    city_list = os.environ.get("CITY_LIST", "").strip()
    if not city_list:
        # 兼容旧的单城市配置(CITY_NAME/CITY_CODE),都没有则用默认四城
        name = os.environ.get("CITY_NAME", "")
        code = os.environ.get("CITY_CODE", "")
        city_list = "{}:{}".format(name, code) if (name and code) else DEFAULT_CITY_LIST
    cities = parse_cities(city_list)
    print("监控城市: " + ", ".join("{}[{}]".format(n, c) for n, c in cities))

    rained_any = False
    for city_name, city_code in cities:
        weather = fetch_weather(city_code, city_name)
        if weather is None:
            continue
        print("天气: {} {}日 白天{} 夜间{} {}~{}℃".format(
            weather["city"], weather["date"], weather["text_day"],
            weather["text_night"], weather["temp_min"], weather["temp_max"]))

        is_raining, message = ask_deepseek(weather)
        print("AI 判断({}): is_raining={}, message={}".format(
            city_name, is_raining, message))

        if not (is_raining and message):
            print("{} 今天不下雨,不推送".format(city_name))
            continue

        title = "{}今日下雨提醒".format(city_name)
        push_wechat(title, message)
        rained_any = True
        print("{} 推送完成".format(city_name))

    if not rained_any:
        print("所有城市均不下雨,不推送,程序结束")


if __name__ == "__main__":
    main()
