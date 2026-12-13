import 'dart:async';

import 'package:flutter/material.dart';

import 'calendar_session.dart';
import 'planner_controller.dart';

class CalendarAccessDialog extends StatefulWidget {
  const CalendarAccessDialog(this.controller, {super.key});
  final PlannerController controller;
  @override
  State<CalendarAccessDialog> createState() => _AccessState();
}

class _AccessState extends State<CalendarAccessDialog> {
  CalendarSession? session;
  Timer? timer;
  bool starting = false;
  String? error;
  Future<void> open(bool write) async {
    setState(() {
      starting = true;
      error = null;
    });
    try {
      final active = await CalendarSession.start(
        widget.controller,
        writable: write,
      );
      if (!mounted) {
        active.close();
        return;
      }
      timer = Timer(CalendarSession.lifetime, () {
        if (!mounted) return;
        setState(() {
          session = null;
          error = '授权已到期';
        });
      });
      setState(() => session = active);
    } catch (_) {
      if (mounted) setState(() => error = '本机连接启动失败');
    } finally {
      if (mounted) setState(() => starting = false);
    }
  }

  @override
  void dispose() {
    timer?.cancel();
    session?.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final active = session;
    return AlertDialog(
      title: const Text('AI 日程连接'),
      scrollable: true,
      content: SizedBox(
        width: 430,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              '仅供本机工具连接。授权后可读取日程和备注；选择读写后，还能直接新增、修改和删除普通定时日程。变更可撤销，开启同步时会同步到其他设备。',
            ),
            const SizedBox(height: 12),
            const Text('授权持续 15 分钟，关闭对话框即终止。只把密钥交给可信的本机工具，勿发到聊天中。'),
            if (error != null) Text(error!),
            if (active != null) ...[
              const Divider(),
              Text(active.writable ? '已允许读写' : '已允许只读'),
              SelectableText(active.uri.toString()),
              const Text('Bearer 密钥'),
              SelectableText(active.token),
              const Text('POST JSON · 按本机时间查询示例'),
              const SelectableText(
                '{"op":"list","start":"2026-12-13T00:00","end":"2026-12-14T00:00"}',
              ),
            ],
          ],
        ),
      ),
      actions: [
        if (active == null) ...[
          TextButton(
            onPressed: starting ? null : () => open(false),
            child: const Text('只读'),
          ),
          TextButton(
            onPressed: starting ? null : () => open(true),
            child: const Text('允许读写'),
          ),
        ],
        FilledButton(
          onPressed: () {
            active?.close();
            Navigator.pop(context);
          },
          child: Text(active == null ? '取消' : '断开连接'),
        ),
      ],
    );
  }
}
