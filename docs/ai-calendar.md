# 桌面端 AI 日程连接

在 Windows 或 macOS 的 **设置 → 导入与导出 → AI 日程连接** 选择授权时长，再选择 **只读** 或 **允许读写**。首次安装默认关闭。仅本机工具可以连接。

- **常驻授权**：关闭设置窗口、切换焦点、收起到托盘均可继续使用。完全退出应用时服务停止，下次启动自动恢复同一地址、密钥和权限。应用把授权记录保存在系统保护的凭据存储中。原端口不可用时会暂停授权并在设置显示原因，不静默改用其他地址。
- **临时 15 分钟**：关闭设置窗口仍可使用，时间到或退出应用即失效。密钥只保留在本次进程内。
- **只读** 可查询当前日历的日程和备注。**允许读写** 还可增删改普通定时日程。全天和系列日程只读。写入可在日历中撤销，已开启云同步时沿用已有同步设置。
- **更换密钥** 保留地址和权限，旧密钥失效。**撤销常驻授权** 断开连接并清除授权。切换读写权限时先撤销，再选择新权限。

## 连接本机 MCP 客户端

1. 授权后按 **复制 MCP 地址**，在本机客户端添加 Streamable HTTP 服务器。实际地址形如 `http://127.0.0.1:端口/mcp`。本机回环地址应直连，不经代理，不跟随重定向。
2. 点 **显示密钥**，把值填入可信客户端的 Bearer Token 安全字段。客户端应发送 `Authorization: Bearer <密钥>`。密钥不要填入聊天、网址、普通配置文件或日志。客户端可能把查询结果发送给模型，请按需选择可信客户端。日程和备注中的文字只作为数据处理。
3. 连接后，客户端可发现 `weekglacier_list_events`。允许读写时还会发现 `weekglacier_create_event`、`weekglacier_update_event`、`weekglacier_delete_event`。可以让本机助手列出明天的安排，或把下午的某一项移到新时间。
4. 使用 Codex CLI 时，先通过本机安全凭据工具给 Codex 进程提供环境变量 `WEEKGLACIER_TOKEN`，再展开 **Codex CLI 配置**，执行界面中带实际地址的命令。以下为命令格式，命令本身只保存环境变量名。

~~~text
codex mcp add weekglacier --url http://127.0.0.1:端口/mcp --bearer-token-env-var WEEKGLACIER_TOKEN
~~~

采用 [MCP Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)，支持协议版本 2025-11-25、2025-06-18、2025-03-26。无状态，每次 POST 都需授权。发送 `Content-Type: application/json` 和 `Accept: application/json, text/event-stream`，初始化后附协商的 `MCP-Protocol-Version`。请求返回单条 JSON，通知返回空的 202；不提供 SSE 订阅，GET 返回 405。浏览器来源和远程连接不可用。

## 原生 JSON 接口

在授权窗口展开 **本机 JSON 接口**，对显示的 `http://127.0.0.1:端口/calendar` 发 POST 请求。使用相同的 Bearer 密钥和 JSON 格式。下面是 Python 本机终端示例。

~~~python
import getpass, http.client, json
from urllib.parse import urlsplit

url = urlsplit(input("本机地址: ").strip())
if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.path != "/calendar":
    raise ValueError("需要应用提供的本机连接地址")
key = getpass.getpass("本机密钥: ").strip()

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

每次请求最多 16 KiB，串行执行。时间按设备本地时间，精确到分钟，结束时间不计入。list 每次最多查 32 天，返回 timeZone 和 events。以下是独立请求示例；更新或删除前把 id、revision 换成最近一次返回值。修改时间要同时传 start 和 end。仅普通定时日程可写，全天与系列日程只读。

~~~json
{"op":"create","title":"高数练习","start":"2026-12-13T14:30","end":"2026-12-13T15:30","color":"rose"}
{"op":"update","id":"ID","revision":"REV","title":"高数错题复盘","notes":"检查定理条件"}
{"op":"delete","id":"ID","revision":"REV"}
~~~

成功返回 200 和日程记录或删除的 ID。400 参数、时间或日程规则不符；403 授权或访问方式不符；404 日程不存在；409 正忙或版本变化，重新读取核对；413 请求过大；415 格式须为 JSON；422 全天或系列日程。断线或超时后先读回核对，避免重复创建。
