import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'calendar_session.dart';
import 'planner_controller.dart';

/// The secure entry alone is not a grant: a fresh install or a revoked
/// preference must never resurrect an old keychain credential.
class CalendarGrantStore {
  static const _vault = FlutterSecureStorage(
    mOptions: MacOsOptions(usesDataProtectionKeychain: false),
  );
  static const _key = 'weekglacier.calendar.grant.v1';
  final _prefs = SharedPreferencesAsync();

  String _digest(String record) =>
      sha256.convert(utf8.encode(record)).toString();

  Future<({int port, String token, bool writable})?> load() async {
    final marker = await _prefs.getString(_key);
    if (marker == null) return null;
    final raw = await _vault.read(key: _key);
    if (raw == null || marker != _digest(raw)) throw const FormatException();
    final data = jsonDecode(raw);
    if (data
        case {
          'port': int port,
          'token': String token,
          'writable': bool writable,
        }
        when port >= 1024 &&
            port <= 65535 &&
            RegExp(r'^[A-Za-z0-9_-]{43}=$').hasMatch(token)) {
      return (port: port, token: token, writable: writable);
    }
    throw const FormatException();
  }

  Future<void> save(CalendarSession session, String token) async {
    final raw = jsonEncode({
      'port': session.uri.port,
      'writable': session.writable,
      'token': token,
    });
    await _vault.write(key: _key, value: raw);
    if (await _vault.read(key: _key) != raw) throw const FormatException();
    await _prefs.setString(_key, _digest(raw));
  }

  Future<void> clear() async {
    try {
      await _prefs.remove(_key);
    } finally {
      await _vault.delete(key: _key);
    }
  }
}

/// Owned by the running planner, never by an authorization dialog.
class CalendarAccess extends ChangeNotifier {
  CalendarAccess(this.controller, {CalendarGrantStore? store})
    : _store = store ?? CalendarGrantStore();
  final PlannerController controller;
  final CalendarGrantStore _store;

  CalendarSession? _session;
  CalendarSession? get session => _session;
  bool _remembered = false;
  bool get hasGrant => _remembered;
  bool _disposed = false;
  bool _suspended = false;
  Completer<void>? _pending;
  bool get busy => _pending != null || _suspended;
  String? _error;
  String? get error => _error;
  String get summary {
    final active = _session;
    if (active == null) {
      return _remembered ? '常驻连接已停止，请查看授权状态' : '为本机 MCP 工具授予常驻或临时权限';
    }
    final scope = active.writable ? '读写' : '只读';
    return active.persistent ? '常驻授权已开启，允许$scope' : '临时授权中，允许$scope';
  }

  Future<void> _change(Future<void> Function() action) async {
    if (_disposed || busy) return;
    final pending = _pending = Completer<void>();
    _error = null;
    notifyListeners();
    try {
      await action();
    } on SocketException {
      _error = _remembered
          ? '常驻连接未启动。原端口无法使用，释放该端口后可恢复，或撤销后重新授权。'
          : '本机端口不可用，连接未启动。';
    } catch (_) {
      _error = '无法读取或保存安全凭据。常驻连接已停止，请检查系统凭据存储。';
    } finally {
      _pending = null;
      pending.complete();
      if (!_disposed) notifyListeners();
    }
  }

  Future<void> _listen({
    required bool persistent,
    required bool writable,
    int port = 0,
    String? savedToken,
  }) async {
    final active = await CalendarSession.start(
      controller,
      writable: writable,
      persistent: persistent,
      port: port,
      savedToken: savedToken,
      beforeListening: persistent && savedToken == null
          ? (bound) async {
              _remembered = true;
              await _store.save(bound, bound.token);
            }
          : null,
      onClosed: _closed,
    );
    if (_disposed || _suspended) {
      await active.close();
    } else {
      _session = active;
    }
  }

  void _closed(CalendarSession active) {
    if (_disposed || _session != active) return;
    _session = null;
    _error = active.persistent ? '本机连接已停止，可以恢复原授权。' : '临时授权已结束。';
    notifyListeners();
  }

  Future<void> restore() => _change(() async {
    if (_session != null) return;
    _remembered = true;
    final saved = await _store.load();
    _remembered = saved != null;
    if (saved == null || _disposed || _suspended) return;
    await _listen(
      persistent: true,
      writable: saved.writable,
      port: saved.port,
      savedToken: saved.token,
    );
  });

  Future<void> authorize({required bool persistent, required bool writable}) =>
      _change(() async {
        if (_session != null || _remembered) return;
        await _listen(persistent: persistent, writable: writable);
      });

  Future<void> rotate() => _change(() async {
    final active = _session;
    if (active == null) return;
    final fresh = CalendarSession.newToken();
    if (active.persistent) {
      try {
        await _store.save(active, fresh);
      } catch (_) {
        await _stop();
        rethrow;
      }
    }
    active.rotateTo(fresh);
  });

  Future<void> _stop() async {
    final active = _session;
    _session = null;
    await active?.close();
  }

  Future<void> revoke() => _change(() async {
    await _stop();
    if (_remembered) {
      try {
        await _store.clear();
        _remembered = false;
      } catch (_) {
        _error = '已停止本次连接。清除授权记录失败，请在退出前再次撤销。';
      }
    }
  });

  /// Updating is not revocation. Wait for any grant change before the
  /// repository is closed; restore only an opted-in grant on rollback.
  Future<void> suspend() async {
    _suspended = true;
    await _pending?.future;
    await _stop();
    if (!_disposed) notifyListeners();
  }

  Future<void> resume() async {
    if (!_suspended) return;
    _suspended = false;
    await restore();
  }

  @override
  void dispose() {
    _disposed = true;
    unawaited(_stop());
    super.dispose();
  }
}
