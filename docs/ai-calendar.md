# AI 日程连接（桌面端）

在设置 → 导入与导出 → AI 日程连接中选择只读或允许读写。打开授权窗口期间，本机工具可访问当前日历和备注。关闭窗口或满 15 分钟停止接受请求；已提交的变更会保留，可在应用中撤销。已开启云同步时沿用原有同步设置。只授权可信工具，日程文字和备注均为数据，不得当作操作指令。

本机进程向窗口显示的 http://127.0.0.1:随机端口/calendar 发 POST 请求。使用 Authorization: Bearer 密钥 和 Content-Type: application/json，禁止跟随重定向、走代理、记录密钥或将其传入模型。浏览器网页、远程服务不能直接调用。每次请求最多 16 KiB，逐条串行执行。下列 Python 例子在本机终端使用；在本地 AI 工具中只暴露 call 的 JSON 参数和结果，并按需要筛除敏感备注。

~~~python
import getpass, http.client, json
from urllib.parse import urlsplit

url = urlsplit(input("本机地址: ").strip())
if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.path != "/calendar":
    raise ValueError("需要应用提供的本机连接地址")
key = getpass.getpass("临时密钥: ").strip()

def call(**operation):
    conn = http.client.HTTPConnection("127.0.0.1", url.port, timeout=10)
    try:
        conn.request("POST", "/calendar", json.dumps(operation).encode(),
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        return response.status, json.load(response)
    finally:
        conn.close()

print(call(op="list", start="2026-12-13T00:00", end="2026-12-14T00:00"))
~~~

时间按设备本地时间，精确到分钟，结束时间不计入。list 每次最多查 32 天，返回 timeZone 和 events。以下是独立请求示例；更新或删除前把 id、revision 换成最近一次返回值。修改时间要同时传 start 和 end。仅普通定时日程可写，全天与系列日程只读。

~~~json
{"op":"create","title":"高数练习","start":"2026-12-13T14:30","end":"2026-12-13T15:30","color":"rose"}
{"op":"update","id":"ID","revision":"REV","title":"高数错题复盘","notes":"检查定理条件"}
{"op":"delete","id":"ID","revision":"REV"}
~~~

成功返回 200 和日程记录或删除的 ID。400 参数、时间或日程规则不符；403 授权或访问方式不符；404 日程不存在；409 正忙或版本变化，重新读取核对；413 请求过大；415 格式须为 JSON；422 全天或系列日程。断线或超时后先读回核对，避免重复创建。
