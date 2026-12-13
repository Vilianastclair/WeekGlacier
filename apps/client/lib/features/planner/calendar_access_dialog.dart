import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'calendar_session.dart';
import 'planner_controller.dart';

class CalendarAccessDialog extends StatefulWidget {
  const CalendarAccessDialog(this.controller, {super.key});
  final PlannerController controller;
  @override
  State<CalendarAccessDialog> createState() => _AccessState();
}

class _AccessState extends State<CalendarAccessDialog> {
  bool _persistent = false;
  bool _reveal = false;
  bool _copied = false;
  final _details = const TextStyle(fontSize: 13, height: 1.5);

  @override
  Widget build(BuildContext context) {
    final access = widget.controller.calendarAccess;
    return ListenableBuilder(
      listenable: access,
      builder: (context, _) {
        final active = access.session;
        final blocked = access.busy;
        final canStart = active == null && !access.hasGrant;
        return PopScope(
          canPop: !blocked,
          child: AlertDialog(
            title: const Text('AI 日程连接'),
            scrollable: true,
            content: SizedBox(
              width: 456,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (canStart) ...[
                    const Text(
                      '只读可查看日程和备注。允许读写后，还能新增、修改和删除普通定时日程。变更可撤销，开启云同步时会同步到其他设备。',
                    ),
                    const SizedBox(height: 16),
                    SegmentedButton<bool>(
                      segments: const [
                        ButtonSegment(value: false, label: Text('临时 15 分钟')),
                        ButtonSegment(value: true, label: Text('常驻授权')),
                      ],
                      selected: {_persistent},
                      onSelectionChanged: blocked
                          ? null
                          : (values) {
                              setState(() => _persistent = values.single);
                            },
                    ),
                    const SizedBox(height: 10),
                    Text(
                      _persistent
                          ? '关闭此窗口后继续连接。退出应用时暂停，下次启动自动恢复，直至你撤销授权。'
                          : '关闭此窗口后仍可连接，15 分钟后自动断开。退出应用即失效。',
                      style: _details,
                    ),
                    const SizedBox(height: 6),
                    Text('仅允许本机工具连接，支持 MCP 和 JSON 接口。', style: _details),
                  ] else if (active != null)
                    ..._connection(context, active)
                  else if (!blocked)
                    const Text('常驻授权已暂停，当前无法连接。'),
                  if (access.error case final error?) ...[
                    const SizedBox(height: 10),
                    Text(
                      error,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ],
                  if (blocked) ...[
                    const SizedBox(height: 10),
                    const LinearProgressIndicator(),
                  ],
                ],
              ),
            ),
            actions: [
              if (canStart)
                for (final write in [false, true])
                  TextButton(
                    onPressed: blocked
                        ? null
                        : () {
                            setState(() {
                              _reveal = false;
                              _copied = false;
                            });
                            access.authorize(
                              persistent: _persistent,
                              writable: write,
                            );
                          },
                    child: Text(write ? '允许读写' : '只读'),
                  )
              else ...[
                TextButton(
                  onPressed: blocked ? null : access.revoke,
                  child: Text(access.hasGrant ? '撤销常驻授权' : '断开连接'),
                ),
                if (active != null)
                  TextButton(
                    onPressed: blocked
                        ? null
                        : () {
                            setState(() => _reveal = false);
                            access.rotate();
                          },
                    child: const Text('更换密钥'),
                  )
                else
                  TextButton(
                    onPressed: blocked ? null : access.restore,
                    child: const Text('恢复连接'),
                  ),
              ],
              FilledButton(
                onPressed: blocked ? null : () => Navigator.pop(context),
                child: Text(canStart ? '取消' : '完成'),
              ),
            ],
          ),
        );
      },
    );
  }

  List<Widget> _connection(BuildContext context, CalendarSession session) {
    final title = Theme.of(context).textTheme.titleSmall;
    final endpoint = session.mcpUri.toString();
    return [
      Text(widget.controller.calendarAccess.summary, style: title),
      const SizedBox(height: 4),
      Text(
        session.persistent
            ? '收起到托盘后仍可连接。退出应用时暂停，下次启动自动恢复。'
            : '本次授权最多 15 分钟，关闭此窗口后仍可连接。',
        style: _details,
      ),
      const Divider(height: 24),
      Text('本机 MCP 地址', style: title),
      Row(
        children: [
          Expanded(child: SelectableText(endpoint)),
          IconButton(
            tooltip: _copied ? '已复制地址' : '复制 MCP 地址',
            icon: Icon(_copied ? Icons.check : Icons.copy_outlined, size: 19),
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: endpoint));
              if (mounted) setState(() => _copied = true);
            },
          ),
        ],
      ),
      Text(
        '在本机客户端选择 Streamable HTTP，将密钥填到 Bearer Token 安全字段。只授权可信工具，切勿把密钥发到聊天中。',
        style: _details,
      ),
      const SizedBox(height: 8),
      TextButton.icon(
        onPressed: () => setState(() => _reveal = !_reveal),
        icon: Icon(
          _reveal ? Icons.visibility_off_outlined : Icons.visibility_outlined,
        ),
        label: Text(_reveal ? '隐藏密钥' : '显示密钥'),
      ),
      if (_reveal) SelectableText(session.token),
      Text('更换密钥后，原密钥立即失效。', style: _details),
      ExpansionTile(
        tilePadding: EdgeInsets.zero,
        title: Text('Codex CLI 配置', style: title),
        expandedAlignment: Alignment.centerLeft,
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '通过本机凭据管理工具向 Codex 进程提供 WEEKGLACIER_TOKEN，再执行以下命令。命令只包含变量名。',
            style: _details,
          ),
          const SizedBox(height: 6),
          SelectableText(
            'codex mcp add weekglacier --url $endpoint --bearer-token-env-var WEEKGLACIER_TOKEN',
          ),
        ],
      ),
      ExpansionTile(
        tilePadding: EdgeInsets.zero,
        childrenPadding: const EdgeInsets.only(bottom: 6),
        title: Text('本机 JSON 接口', style: title),
        expandedAlignment: Alignment.centerLeft,
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SelectableText(session.uri.toString()),
          Text('POST 请求使用相同的 Bearer 密钥和本机时间。', style: _details),
          const SelectableText(
            '{"op":"list","start":"2026-12-13T00:00","end":"2026-12-14T00:00"}',
          ),
        ],
      ),
    ];
  }
}
