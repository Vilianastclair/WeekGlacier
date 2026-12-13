import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:uuid/uuid.dart';
import 'package:weekglass_domain/weekglass_domain.dart';

import 'planner_controller.dart';

/// Lifetime is bounded by the permission dialog and the absolute deadline.
class CalendarSession {
  CalendarSession._(this.controller, this._server, this.writable, this.token) {
    _server.idleTimeout = const Duration(seconds: 10);
    _server.listen((r) => unawaited(_serve(r)), onError: (Object _) => close());
    _timer = Timer(lifetime, close);
  }
  static const lifetime = Duration(minutes: 15);
  final PlannerController controller;
  final HttpServer _server;
  final bool writable;
  final String token;
  late final Timer _timer;
  final _age = Stopwatch()..start();
  bool _closed = false;
  bool _busy = false;
  Uri get uri => Uri.parse('http://127.0.0.1:${_server.port}/calendar');
  static Future<CalendarSession> start(
    PlannerController controller, {
    required bool writable,
  }) async {
    final rng = Random.secure();
    final key = base64Url.encode(List.generate(32, (_) => rng.nextInt(256)));
    return CalendarSession._(
      controller,
      await HttpServer.bind(InternetAddress.loopbackIPv4, 0),
      writable,
      key,
    );
  }

  void close() {
    if (_closed) return;
    _closed = true;
    _timer.cancel();
    unawaited(_server.close(force: true));
  }

  Future<void> _serve(HttpRequest request) async {
    final response = request.response;
    response.headers.contentType = ContentType.json;
    response.headers.set('Cache-Control', 'no-store');
    response.persistentConnection = false;
    try {
      final headers = request.headers;
      if (request.method != 'POST' ||
          request.uri.toString() != '/calendar' ||
          headers['origin'] != null ||
          headers['sec-fetch-site'] != null ||
          headers.value('host') != uri.authority ||
          headers.value('authorization') != 'Bearer $token') {
        throw 403;
      }
      if (headers.contentType?.mimeType != 'application/json') throw 415;
      if (request.contentLength > 16384) throw 413;
      final buffer = <int>[];
      var size = 0;
      await for (final chunk in request.timeout(const Duration(seconds: 5))) {
        size += chunk.length;
        if (size > 65536) throw 413;
        if (size > 16384) continue;
        buffer.addAll(chunk);
      }
      if (size > 16384) throw 413;
      final data = jsonDecode(utf8.decode(buffer));
      if (data is! Map<String, dynamic>) throw 400;
      if (_closed || _age.elapsed >= lifetime) throw 403;
      if (_busy) throw 409;
      _busy = true;
      try {
        response.write(jsonEncode(await _execute(data)));
      } finally {
        _busy = false;
      }
    } catch (e) {
      final code = e is int
          ? e
          : e is StateError
          ? 409
          : e is ArgumentError || e is FormatException
          ? 400
          : 500;
      response.statusCode = code;
      response.write(jsonEncode({'error': code}));
    } finally {
      try {
        await response.close();
      } on IOException {
        /* Peer disconnected during shutdown. */
      }
    }
  }

  Map<String, Object?> _row(CalendarEvent e) => {
    'id': e.id,
    'title': e.title,
    'start': _time(e.startLocal),
    'end': _time(e.endLocal),
    'allDay': e.isAllDay,
    'revision': e.updatedAtUtc.toIso8601String(),
    'color': e.color.key,
    'notes': e.notes,
  };
  String _time(DateTime value) => value.toIso8601String().substring(0, 16);
  DateTime _date(dynamic raw) {
    if (raw is! String ||
        !RegExp(r'^\d{4}-\d\d-\d\dT\d\d:\d\d$').hasMatch(raw)) {
      throw 400;
    }
    final value = DateTime.parse(raw);
    if (value.toIso8601String().substring(0, 16) != raw) throw 400;
    return value;
  }

  Future<Object> _execute(Map<String, dynamic> data) async {
    final op = data['op'];
    if (op == 'list') {
      final start = _date(data['start']), end = _date(data['end']);
      if (!end.isAfter(start) ||
          end.difference(start) > const Duration(days: 32)) {
        throw 400;
      }
      return {
        'timeZone': controller.timeZoneId,
        'events': [
          for (final e in controller.events)
            if (e.startLocal.isBefore(end) && e.endLocal.isAfter(start))
              _row(e),
        ],
      };
    }
    if (!writable) throw 403;
    if (!{'create', 'update', 'delete'}.contains(op)) throw 400;
    final allowed = {
      'op',
      if (op != 'create') ...['id', 'revision'],
      if (op != 'delete') ...['start', 'end', 'title', 'notes', 'color'],
    };
    if (data.keys.any((k) => !allowed.contains(k))) throw 400;
    CalendarEvent? old;
    if (op != 'create') {
      old = controller.events.where((e) => e.id == data['id']).firstOrNull;
      if (old == null) throw 404;
      if (old.updatedAtUtc.toIso8601String() != data['revision']) throw 409;
      if (old.isAllDay || old.seriesId != null || old.recurrenceRule != null) {
        throw 422;
      }
      if (op == 'delete') {
        if (await controller.deleteEvent(old.id) == null) throw 409;
        return {'deleted': old.id};
      }
      if (data.length == 3) throw 400;
    }
    final title = data.containsKey('title') ? data['title'] : old?.title;
    final notes = data.containsKey('notes') ? data['notes'] : old?.notes;
    if (title is! String ||
        title.trim().isEmpty ||
        title.length > 200 ||
        (notes != null && (notes is! String || notes.length > 4000))) {
      throw 400;
    }
    final color = data.containsKey('color')
        ? EventColor.values.where((c) => c.key == data['color']).firstOrNull
        : old?.color ?? EventColor.mistBlue;
    if (color == null) throw 400;
    final changeTime =
        old == null || data.containsKey('start') || data.containsKey('end');
    final start = changeTime ? _date(data['start']) : old.startLocal;
    final end = changeTime ? _date(data['end']) : old.endLocal;
    if (!end.isAfter(start)) throw 400;
    final event = CalendarEvent.timed(
      id: old?.id ?? const Uuid().v4(),
      title: title.trim(),
      notes: notes as String?,
      color: color,
      startLocal: start,
      endLocal: end,
      timeZoneId: old?.timeZoneId ?? controller.timeZoneId,
      importSource: old?.importSource,
      importFingerprint: old?.importFingerprint,
      createdAtUtc: old?.createdAtUtc,
      version: (old?.version ?? 0) + 1,
    );
    await controller.saveEvent(event);
    return _row(event);
  }
}
